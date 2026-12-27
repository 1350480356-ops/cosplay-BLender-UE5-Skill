// On-demand Windows broker. Only anonymous evidence crosses into the signer.
// No task scheduler, inbound network listener, caller-provided command or private key export.
using System;
using System.IO;
using System.IO.Pipes;
using System.ServiceProcess;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Diagnostics;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Security.Cryptography.X509Certificates;
using System.Threading;
using System.Threading.Tasks;
using System.Reflection;
using System.ComponentModel;
using System.Collections.Generic;
using Microsoft.Win32.SafeHandles;

namespace CosReview {
internal sealed class Issuer : ServiceBase {
    const string NameId = "CosBlindIssuer";
    const string PipeId = "CosBlindIssuer.paired2.cases";
    const long MaxPacket = 2147483648L;
    static readonly Encoding Utf8 = new UTF8Encoding(false,true);
    static readonly string Image = Assembly.GetExecutingAssembly().Location;
    static readonly string Bin = Path.GetDirectoryName(Image);
    static readonly string Sys = Environment.SystemDirectory;
    static readonly string Data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),"COSBackplateLab");
    static readonly string Temp = Path.Combine(Data,"work","Private");
    static readonly string RelayTemp = Path.Combine(Data,"work","Session");
    static readonly string LogFile = Path.Combine(Data,@"state\events.log");
    static readonly SecurityIdentifier Sid = (SecurityIdentifier)new NTAccount("NT SERVICE",NameId).Translate(typeof(SecurityIdentifier));
    static readonly SecurityIdentifier OwnerId = new SecurityIdentifier(File.ReadAllText(Path.Combine(Bin,"operator.sid")).Trim());
    public Issuer(){ServiceName=NameId;AutoLog=false;CanStop=true;}
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetNamedPipeClientProcessId(SafePipeHandle h,out uint pid);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetNamedPipeServerProcessId(SafePipeHandle h,out uint pid);
    [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr OpenProcess(uint rights,bool inherit,uint pid);
    [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr h,uint flags,StringBuilder buffer,ref int size);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
    [DllImport("advapi32.dll",SetLastError=true)] static extern bool QueryServiceStatusEx(IntPtr h,int level,byte[] dest,int length,out int needed);

    static void Require(bool allowed,string why) { if(!allowed) throw new InvalidOperationException(why); }
    static bool Same(string a,string b) {return string.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static void Record(string text) {
        try { File.AppendAllText(LogFile, DateTime.UtcNow.ToString("s")+"Z "+text.Replace("\n"," ").Replace("\r"," ")+"\n",Utf8); }
        catch(Exception){}
    }
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("advapi32.dll", SetLastError=true)] static extern bool GetKernelObjectSecurity(IntPtr h, int flags,byte[] data, int capacity, out int size);
    [DllImport("advapi32.dll", SetLastError=true)] static extern bool SetKernelObjectSecurity(IntPtr h,int flags,byte[] data);
    static void AllowOwnImageCheck() {
        // Only this running relay grants the virtual service permission to check its executable.
        // No access to memory, handles, tokens or threads. The grant ends with this process.
        const int Dacl=4; int size;
        IntPtr self=GetCurrentProcess();
        GetKernelObjectSecurity(self,Dacl,null,0,out size);
        Require(size>0&&size<1048576,"could not read self permissions");
        byte[] orig=new byte[size];
        Require(GetKernelObjectSecurity(self,Dacl,orig,size,out size),"cannot validate self");
        var desc=new RawSecurityDescriptor(orig,0);
        var list=desc.DiscretionaryAcl;
        Require(list!=null,"self ACL missing");
        list.InsertAce(list.Count,new CommonAce(AceFlags.None,AceQualifier.AccessAllowed,0x1000,Sid,false,null));
        byte[] target=new byte[desc.BinaryLength];
        desc.GetBinaryForm(target,0);
        Require(SetKernelObjectSecurity(self,Dacl,target),"cannot grant image check");
    }
    static void CheckClient(SafePipeHandle pipe) {
        uint pid;
        Require(GetNamedPipeClientProcessId(pipe,out pid),"caller unavailable");
        IntPtr h=OpenProcess(0x1000,false,pid); // PROCESS_QUERY_LIMITED_INFORMATION
        if(h==IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error(),"caller image access denied");
        try{
            var buffer=new StringBuilder(32768);
            int n=buffer.Capacity;
            Require(QueryFullProcessImageName(h,0,buffer,ref n) && Same(buffer.ToString(),Image),"wrong relay executable");
        } finally {CloseHandle(h);}
    }
    [DllImport("advapi32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr OpenSCManager(string host,string name,int access);
    [DllImport("advapi32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr OpenService(IntPtr manager,string name,int access);
    [DllImport("advapi32.dll")] static extern bool CloseServiceHandle(IntPtr handle);
    static void CheckServer(SafePipeHandle pipe, ServiceController service) {
        uint pid;
        Require(GetNamedPipeServerProcessId(pipe,out pid),"unknown service");
        int needed; byte[] data=new byte[64];
        IntPtr mgr=OpenSCManager(null,null,1);Require(mgr!=IntPtr.Zero,"SCM unavailable");
        try{
            IntPtr handle=OpenService(mgr,NameId,4);Require(handle!=IntPtr.Zero,"service query rights");
            try{
                Require(QueryServiceStatusEx(handle,0,data,data.Length,out needed) &&
                        pid==BitConverter.ToUInt32(data,28) && pid!=0, "service endpoint mismatch");
            }finally{CloseServiceHandle(handle);}
        }finally{CloseServiceHandle(mgr);}
    }
    static void WriteFrame(Stream s,string line){
        byte[] bytes=Utf8.GetBytes(line);
        Require(bytes.Length<=192*1024*1024,"frame too large");
        byte[] header=BitConverter.GetBytes(bytes.Length);
        s.Write(header,0,4);s.Write(bytes,0,bytes.Length);s.Flush();
    }
    static byte[] ReadExact(Stream s,int n){
        var b=new byte[n];int off=0;
        while(off<n){
            int len=s.Read(b,off,n-off);
            if(len==0)throw new EndOfStreamException("Relay disconnected");
            off+=len;
        }
        return b;
    }
    static string ReadFrame(Stream s, int limit){
        int n=BitConverter.ToInt32(ReadExact(s,4),0);
        Require(n>0 && n<=limit,"unexpected response length");
        return Utf8.GetString(ReadExact(s,n));
    }
    static void Transfer(Stream input,Stream output,long length) {
        byte[] buffer=new byte[1024*256];
        while(length>0){
            int n=input.Read(buffer,0,(int)Math.Min(buffer.Length,length));
            if(n<=0)throw new EndOfStreamException("Incomplete evidence");
            output.Write(buffer,0,n);length-=n;
        }
        output.Flush();
    }
    static Process NewChild(string path,string args,string cwd,string tmp,bool clean) {
        var start = new ProcessStartInfo(path,args) {WorkingDirectory=cwd, UseShellExecute=false,
            RedirectStandardOutput=true,RedirectStandardError=true,RedirectStandardInput=true,
            StandardOutputEncoding=Utf8,CreateNoWindow=true};
        if(clean) {
            start.EnvironmentVariables.Clear();
            string win=Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            start.EnvironmentVariables["SystemRoot"]=win;
            start.EnvironmentVariables["WINDIR"]=win;
            start.EnvironmentVariables["PATH"]=Sys+";"+win;
            start.EnvironmentVariables["ProgramData"]=Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData);
            start.EnvironmentVariables["ProgramFiles"]=Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
            start.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
        } else {
            string[] strip={"OPENAI_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE",
              "CODEX_HOME","CODEX_THREAD_ID","CODEX_TURN_ID","CODEX_CI","CODEX_INTERNAL_ORIGINATOR_OVERRIDE",
              "CODEX_MANAGED_BY_NPM","CODEX_MANAGED_BY_BUN",
              "RUST_LOG","RUST_BACKTRACE","CODEX_CONFIG","CODEX_REMOTE_AUTH_TOKEN"};
            foreach(string key in strip)start.EnvironmentVariables.Remove(key);
        }
        foreach(string key in new string[]{"TEMP","TMP","TMPDIR"})start.EnvironmentVariables[key]=tmp;
        Process p=new Process(); p.StartInfo=start;
        p.ErrorDataReceived+=(sender,e)=>{};
        p.Start(); p.BeginErrorReadLine(); p.StandardInput.AutoFlush=true;
        return p;
    }
    static string ChildLine(Process p) {
        var t=p.StandardOutput.ReadLineAsync();
        if(!t.Wait(TimeSpan.FromMinutes(15)))throw new System.TimeoutException("Operation timed out");
        string line=t.Result;
        if(line==null)throw new InvalidDataException("Component closed before completing the job");
        return line;
    }
    static void Finish(Process p) {
        if(p==null)return;
        try {p.StandardInput.Close();if(!p.WaitForExit(5000))p.Kill();}catch(Exception){}
        p.Dispose();
    }
    Process supervisor;
    volatile bool stop;
    NamedPipeServerStream current;
    protected override void OnStart(string[] args) {
        stop=false;
        var th=new Thread(Serve); th.IsBackground=true;th.Start();
    }
    protected override void OnStop() {
        stop=true;
        if(current!=null)try{current.Dispose();}catch(Exception){}
        if(supervisor!=null)try{supervisor.Kill();}catch(Exception){}
    }
    void Serve() {
        try {
            Require(WindowsIdentity.GetCurrent().User.Equals(Sid),"incorrect service identity");
            var acl=new PipeSecurity();
            acl.SetAccessRuleProtection(true,false);
            acl.AddAccessRule(new PipeAccessRule(new SecurityIdentifier(WellKnownSidType.NetworkSid,null),PipeAccessRights.FullControl,AccessControlType.Deny));
            acl.AddAccessRule(new PipeAccessRule(Sid,PipeAccessRights.FullControl,AccessControlType.Allow));
            acl.AddAccessRule(new PipeAccessRule(OwnerId,PipeAccessRights.ReadWrite|PipeAccessRights.Synchronize,AccessControlType.Allow));
            while(!stop) {
                using(var pipe=new NamedPipeServerStream(PipeId,PipeDirection.InOut,1,PipeTransmissionMode.Byte,
                         PipeOptions.Asynchronous,65536,65536,acl)) {
                    current=pipe;
                    var pending=pipe.BeginWaitForConnection(null,null);
                    if(!pending.AsyncWaitHandle.WaitOne(24000))break;
                    pipe.EndWaitForConnection(pending);
                    try {
                        CheckClient(pipe.SafePipeHandle);
                        string operation=ReadFrame(pipe,48);
                        Require(operation=="CHECK" || operation=="ISSUE" || operation=="ENROLL","wrong action");
                        WriteFrame(pipe,"READY");
                        Process p=NewChild(Path.Combine(Bin,@"runtime\python.exe"),"-I -B -X utf8 scripts\\issuer.py "+operation,Bin,Temp,true);
                        supervisor=p;
                        try{
                            if(operation=="ISSUE"){
                                long size=BitConverter.ToInt64(ReadExact(pipe,8),0);
                                Require(size>50&&size<=MaxPacket,"unsupported packet size");
                                byte[] len=BitConverter.GetBytes(size);
                                p.StandardInput.BaseStream.Write(len,0,len.Length);
                                Transfer(pipe,p.StandardInput.BaseStream,size);
                            }
                            for(;;){
                                string line=ChildLine(p);
                                if(line=="RX"){
                                    WriteFrame(pipe,line);
                                    string answer=ReadFrame(pipe,32*1024*1024);
                                    Require(answer.IndexOf('\n')<0 && answer.IndexOf('\r')<0, "invalid message");
                                    byte[] raw=Utf8.GetBytes(answer+"\n");
                                    p.StandardInput.BaseStream.Write(raw,0,raw.Length);
                                    p.StandardInput.BaseStream.Flush();
                                }else if(line.StartsWith("TX ") || line.StartsWith("PROGRESS ")){
                                    WriteFrame(pipe,line);
                                }else if(line.StartsWith("DONE ")||line.StartsWith("FAIL ")){
                                    Record(operation+" "+line.Substring(0,4));
                                    WriteFrame(pipe,line);
                                    break;
                                }else{throw new InvalidDataException("unknown service message");}
                            }
                        }finally{ supervisor=null;Finish(p); }
                    }catch(Exception ex){
                        Record("handoff rejected "+ex.GetType().Name+" "+ex.Message);
                        try{WriteFrame(pipe,"FAIL {\"status\":\"HOLD\",\"reason\":\"handoff rejected\"}");}catch(Exception){}
                    }
                }
                current=null;
            }
        }catch(Exception ex){ Record("stopped "+ex.GetType().Name+" "+ex.Message); }
        finally {if(!stop) Stop();}
    }
    static string CodexPath() {
        // Only the signed OpenAI desktop package, never a binary supplied by an evidence file.
        string ps=Path.Combine(Sys,@"WindowsPowerShell\v1.0\powershell.exe");
        string command="$ErrorActionPreference='Stop';$p=Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1;"+
           "$c=Join-Path $p.InstallLocation 'app\\resources\\codex.exe';$s=Get-AuthenticodeSignature -LiteralPath $c;"+
           "if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'CN=.?.?OpenAI'){exit 23};Write-Output $c";
        var psi=new ProcessStartInfo(ps,"-NoLogo -NoProfile -NonInteractive -Command \""+command+"\""){
            UseShellExecute=false, RedirectStandardOutput=true, RedirectStandardError=true, CreateNoWindow=true};
        psi.EnvironmentVariables["PSModulePath"]=Path.Combine(Sys,@"WindowsPowerShell\v1.0\Modules");
        using(var p=Process.Start(psi)) {
            if(!p.WaitForExit(30000))throw new System.TimeoutException("Codex package check timed out");
            string path=p.StandardOutput.ReadToEnd().Trim();
            string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"WindowsApps");
            Require(p.ExitCode==0 && path.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase) &&
                    Regex.IsMatch(path.Substring(root.Length+1),@"^OpenAI\.Codex_[0-9.]+_x64__2p2nqsd0c76g0\\app\\resources\\codex\.exe$",RegexOptions.IgnoreCase)
                    && File.Exists(path),"signed Codex desktop package unavailable");
            return path;
        }
    }
    static int Client(string[] args) {
        Require(WindowsIdentity.GetCurrent().User.Equals(OwnerId),"this operator is not enrolled");
        AllowOwnImageCheck();
        string op=args[0];
        Require((op=="CHECK"&&args.Length==1)||(op=="ISSUE"&&args.Length==2)||
                (op=="ENROLL"&&args.Length==1&&new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator)),
                "use CHECK or ISSUE packet");
        string exe=op=="ENROLL"?null:CodexPath();
        string session=Path.Combine(RelayTemp,Guid.NewGuid().ToString("N"));
        Process codex=null;
        try {
            using(var sc=new ServiceController(NameId)) {
                sc.Refresh();
                if(sc.Status==ServiceControllerStatus.StopPending)
                    sc.WaitForStatus(ServiceControllerStatus.Stopped,TimeSpan.FromSeconds(15));
                if(sc.Status==ServiceControllerStatus.Stopped)sc.Start();
                sc.WaitForStatus(ServiceControllerStatus.Running,TimeSpan.FromSeconds(22));
                using(var pipe=new NamedPipeClientStream(".",PipeId,PipeDirection.InOut,PipeOptions.None,TokenImpersonationLevel.Identification)) {
                    pipe.Connect(20000);
                    CheckServer(pipe.SafePipeHandle,sc);
                    WriteFrame(pipe,op);
                    Require(ReadFrame(pipe,1024)=="READY","issuer rejected caller");
                    if(op=="ISSUE"){
                        using(var f=new FileStream(args[1],FileMode.Open,FileAccess.Read,FileShare.Read)){
                            Require(f.Length>50&&f.Length<=MaxPacket,"invalid input size");
                            pipe.Write(BitConverter.GetBytes(f.Length),0,8);
                            Transfer(f,pipe,f.Length);
                        }
                    }
                    for(;;){
                        string msg=ReadFrame(pipe,192*1024*1024);
                        if(msg.StartsWith("DONE ") || msg.StartsWith("FAIL ")){
                            Console.WriteLine(msg.Substring(5));return msg.StartsWith("DONE ")?0:2;
                        }
                        if(msg.StartsWith("PROGRESS ")){Console.Error.WriteLine(msg.Substring(9));continue;}
                        Require(op!="ENROLL","no transport while enrolling");
                        if(msg.StartsWith("TX ")){
                            if(codex==null){
                                Directory.CreateDirectory(session);
                                codex=NewChild(exe,"app-server --listen stdio:// --forced-login-method chatgpt --log-dir \""+session+"\"",session,session,false);
                            }
                            byte[] bytes=Utf8.GetBytes(msg.Substring(3)+"\n");
                            codex.StandardInput.BaseStream.Write(bytes,0,bytes.Length);
                            codex.StandardInput.BaseStream.Flush();
                        } else if(msg=="RX" && codex!=null){
                            WriteFrame(pipe,ChildLine(codex));
                        } else throw new InvalidDataException("unknown job action");
                    }
                }
            }
        } finally {
            Finish(codex);
            if(Directory.Exists(session) && (new DirectoryInfo(session).Attributes&FileAttributes.ReparsePoint)==0) {
                // The authenticated client receives its own single-use diagnostic folder.
                foreach(string file in Directory.GetFiles(session)) {
                    string name=Path.GetFileName(file);
                    if(Regex.IsMatch(name,@"^(?:logs_[0-9]+\.sqlite(?:-(?:wal|shm|journal))?|\.sqlite-maintenance\.lock|codex-app-server\.log(?:\.[0-9-]+)?)$") &&
                       (File.GetAttributes(file)&FileAttributes.ReparsePoint)==0)
                        try{File.Delete(file);}catch(Exception){}
                }
                try{Directory.Delete(session,false);}catch(Exception){}
            }
        }
    }
    public static int Main(string[] args) {
        if(args.Length==0){ServiceBase.Run(new Issuer());return 0;}
        Console.OutputEncoding=Utf8;
        try{return Client(args);}
        catch(Exception ex){Console.Error.WriteLine("HOLD "+ex.Message);return 2;}
    }
}
}
