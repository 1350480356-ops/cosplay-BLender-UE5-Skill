"""Offline project-level choice. Uses the standard Tk runtime only when a window is requested."""
import os
import sys

def choose(name):
    import tkinter as tk
    from tkinter import font
    root=tk.Tk()
    root.withdraw()
    try:
        root.title('选择审片方式 · COS Backplate Lab')
        root.resizable(False,False)
        paper='#f5f4ef';ink='#192e32';sub='#465a60'
        root.configure(bg=paper)
        families=set(font.families(root))
        family=next((f for f in ('Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC')if f in families),'TkDefaultFont')
        en=not any(f in families for f in ('Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Noto Sans CJK SC','SimSun'))and not sys.platform.startswith('win')
        def tx(zh,english):return english if en else zh
        if en:root.title('Choose a review · COS Backplate Lab')
        root.option_add('*Font',(family,10))
        scale=min(1.6,max(.85,root.winfo_fpixels('1i')/96.))
        unit=lambda n:max(1,round(n*scale))
        width=min(root.winfo_screenwidth()-unit(72),unit(700))
        px=unit(25)
        def label(parent,txt,size=10,color=sub,bold=False,wrap=None):
            return tk.Label(parent,text=txt,fg=color,bg=parent.cget('bg'),padx=0,pady=0,justify='left',
                            anchor='w',font=(family,size,'bold'if bold else 'normal'),wraplength=wrap or width-2*px)
        answer=[None]
        def finish(value):
            answer[0]=value
            root.quit()
        head=tk.Frame(root,bg=ink,padx=px,pady=unit(14));head.pack(fill='x')
        label(head,'COS BACKPLATE LAB     /     '+tx('项目设置','PROJECT SETUP'),9,'#a4dacc',True).pack(fill='x')
        label(head,tx('本项目选哪种审片方式？','How should this project be reviewed?'),16,'#ffffff',True).pack(fill='x',pady=(unit(8),unit(6)))
        brief=' '.join(str(name).split())
        if len(brief)>34:brief=brief[:33]+'…'
        label(head,brief+'    ·    '+tx('默认四格  2 × 2','Default grid  2 × 2'),10,'#d7e6e3').pack(fill='x')
        body=tk.Frame(root,bg=paper,padx=px,pady=unit(12));body.pack(fill='both',expand=True)
        entries={}
        def card(key,title,meta,copy,color,caption):
            box=tk.Frame(body,bg='#ffffff',highlightbackground='#d6dedb',highlightthickness=1,padx=unit(16),pady=unit(10))
            box.pack(fill='x',pady=(0,unit(11)))
            button=tk.Button(box,name=key,text=caption,bg=color,fg='white',activebackground=ink,activeforeground='white',
                 borderwidth=0,highlightthickness=1,highlightcolor=color,padx=unit(14),pady=unit(9),cursor='hand2',
                 font=(family,10,'bold'),command=lambda:finish(key))
            button.pack(side='right',padx=(unit(12),0))
            panel=tk.Frame(box,bg='#ffffff');panel.pack(side='left',expand=True,fill='x')
            limit=width-2*px-unit(55)-button.winfo_reqwidth()
            label(panel,title,13,ink,True,limit).pack(fill='x')
            label(panel,meta,10,color,True,limit).pack(fill='x',pady=(unit(4),unit(4)))
            label(panel,copy,10,sub,False,limit).pack(fill='x')
            entries[key]=button
        card('quick',tx('原版 · 快速审片','Original · Quick'),tx('用时较短，适合试稿和快速迭代','Faster for drafts and iterations'),
             tx('当前会话看图自评，检查每格、每件道具和整图。无需独立签发。','The current session reviews each tile, object and final image. No independent sign-off.'),
             '#176557',tx('选择原版','Use quick'))
        card('balanced',tx('中档 · 均衡审片','Balanced · Focused review'),tx('12 小时审片预算，含一轮返修','12-hour review budget with one rework round'),
             tx('逐件技术核查，四格与重点件独立判读。整幅和原寸均需签发，使用 Codex 额度。超时保留待审。','Technical checks on all objects. Independent checks on tiles, key items, full frames and native crops. Uses quota. Timeout keeps work pending.'),
             '#405888',tx('选择中档','Use balanced'))
        card('strict',tx('新版 · 严格审片','New · Strict'),tx('逐件独审，复杂项目可能超过 50 小时','Every item reviewed. Complex jobs can exceed 50 hours.'),
             tx('独立判读、复核签发，低分返修。检查更细，有助于提高整体精细度，会使用已登录的 Codex 额度。','Independent review, sign-off and revisions focus on fine detail and use your signed-in Codex quota.'),
             '#8b501d',tx('选择新版','Use strict'))
        label(body,tx('三档都保留布料模拟、装配检测、零件精雕和原寸复查。','All keep cloth, assembly, part detailing and native-size inspection.'),10,ink,True).pack(fill='x',pady=(unit(3),unit(9)))
        foot=tk.Frame(body,bg=paper);foot.pack(fill='x')
        button=tk.Button(foot,name='cancel',text=tx('取消','Cancel'),fg=sub,bg=paper,relief='flat',cursor='hand2',font=(family,10),
                         command=lambda:finish(None))
        button.pack(side='right')
        label(foot,tx('只对这个项目版本生效。取消后不建档、不送审。','Saved for this edition only. Cancel leaves no project or submission.'),9,sub,False,width-2*px-unit(80)).pack(side='left')
        root.protocol('WM_DELETE_WINDOW',lambda:finish(None))
        root.bind('<Escape>',lambda event:finish(None))
        for b in (*entries.values(),button):b.bind('<Return>',lambda event,btn=b:btn.invoke())
        root.update_idletasks()
        height=root.winfo_reqheight()
        if height>root.winfo_screenheight()-unit(58)or width<unit(432):
            raise RuntimeError('显示区域较小，请在对话中回复原版、中档或新版。')
        x=(root.winfo_screenwidth()-width)//2;y=(root.winfo_screenheight()-height)//2
        root.geometry(f'{width}x{height}+{x}+{y}')
        root.deiconify()
        root.lift()
        root.mainloop()
        return answer[0]
    finally:
        root.destroy()

