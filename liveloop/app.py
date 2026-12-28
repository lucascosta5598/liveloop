from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .core import LiveLoopCore
from .domain import SessionState
from .game_automation import GameCalibration, WindowsWindowLocator

COLORS = {"bg":"#0B1220","sidebar":"#101827","panel":"#172033","panel2":"#222E43","border":"#475569","text":"#F8FAFC","muted":"#A8B5C8","green":"#4ADE80","amber":"#FBBF24","red":"#F87171","blue":"#38BDF8"}
STATE_COLORS = {"LIVE":COLORS["green"],"READY":COLORS["blue"],"DEGRADED":COLORS["amber"],"FAILED":COLORS["red"],"PAUSED":COLORS["amber"]}
NAV_ITEMS = ("Visão geral","Laboratório da cobra","Simulador de eventos","Jogo e calibração","Perfis e configuração","Diagnóstico","Logs")

def default_data_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LiveLoop"

class LiveLoopApp(tk.Tk):
    def __init__(self, core: LiveLoopCore | None = None):
        super().__init__()
        self.core=core or LiveLoopCore(default_data_dir());self._ensure_owned_arena_profile();self.title("LiveLoop — Console de operação");self.geometry("1240x790");self.minsize(1020,680);self.configure(bg=COLORS["bg"]);self.protocol("WM_DELETE_WINDOW",self._close)
        self.events=queue.Queue();self.busy=False;self.avatar_photo=None;self.avatar_image_label=None;self.snake_running=False;self.snake_tick_ms=90;self.snake_canvas=None;self.core.subscribe(lambda kind,payload:self.events.put((kind,payload)))
        self._styles();self._layout();self.bind_all("<Control-d>",lambda _event:self._show("Diagnóstico"));self.bind_all("<Control-e>",lambda _event:self._show("Simulador de eventos"));self.bind_all("<F5>",lambda _event:self._run_diagnostics())
        self._show("Visão geral" if self.core.db.get_setting("onboarding_complete",False) else "Boas-vindas");self.after(120,self._poll);self.after(500,self._refresh_metrics);self.after(self.snake_tick_ms,self._snake_loop)

    def _styles(self):
        style=ttk.Style(self);style.theme_use("clam")
        style.configure("TFrame",background=COLORS["bg"]);style.configure("Panel.TFrame",background=COLORS["panel"]);style.configure("TLabel",background=COLORS["bg"],foreground=COLORS["text"],font=("Segoe UI",10));style.configure("Muted.TLabel",foreground=COLORS["muted"]);style.configure("Title.TLabel",font=("Segoe UI Semibold",22));style.configure("Section.TLabel",background=COLORS["panel"],font=("Segoe UI Semibold",13))
        style.configure("TButton",font=("Segoe UI Semibold",10),padding=(16,11),background=COLORS["panel2"],foreground=COLORS["text"],borderwidth=1,focusthickness=2,focuscolor=COLORS["blue"]);style.map("TButton",background=[("active",COLORS["border"]),("pressed","#334155"),("disabled",COLORS["panel"])],foreground=[("disabled",COLORS["muted"])])
        style.configure("Accent.TButton",background=COLORS["green"],foreground="#07130B");style.map("Accent.TButton",background=[("active","#86EFAC"),("pressed","#22C55E")]);style.configure("Danger.TButton",background=COLORS["red"],foreground="#1F0808")
        style.configure("TEntry",fieldbackground=COLORS["panel2"],foreground=COLORS["text"],insertcolor=COLORS["text"],padding=9);style.configure("TCombobox",fieldbackground=COLORS["panel2"],foreground=COLORS["text"],padding=8);style.configure("TCheckbutton",background=COLORS["panel"],foreground=COLORS["text"],padding=5);style.map("TCheckbutton",background=[("active",COLORS["panel"])])

    def _layout(self):
        sidebar=tk.Frame(self,bg=COLORS["sidebar"],width=230);sidebar.pack(side="left",fill="y");sidebar.pack_propagate(False)
        tk.Label(sidebar,text="LIVELOOP",bg=COLORS["sidebar"],fg=COLORS["text"],font=("Segoe UI Semibold",18)).pack(anchor="w",padx=24,pady=(25,3));tk.Label(sidebar,text="OPERATION CONSOLE",bg=COLORS["sidebar"],fg=COLORS["muted"],font=("Segoe UI",8)).pack(anchor="w",padx=24,pady=(0,24))
        self.nav={}
        for name in NAV_ITEMS:
            button=tk.Button(sidebar,text=name,anchor="w",command=lambda page=name:self._show(page),bg=COLORS["sidebar"],fg=COLORS["muted"],activebackground=COLORS["panel2"],activeforeground=COLORS["text"],relief="flat",font=("Segoe UI",10),padx=22,pady=12,cursor="hand2",takefocus=True);button.pack(fill="x",padx=8,pady=2);self.nav[name]=button
        tk.Label(sidebar,text="ARENA 3D LOCAL • SEM TIKTOK",bg=COLORS["sidebar"],fg=COLORS["green"],font=("Segoe UI Semibold",8),wraplength=185,justify="left").pack(side="bottom",anchor="w",padx=24,pady=22)
        outer=ttk.Frame(self);outer.pack(side="left",fill="both",expand=True);header=ttk.Frame(outer);header.pack(fill="x",padx=28,pady=(18,8));self.page_title=ttk.Label(header,text="",style="Title.TLabel");self.page_title.pack(side="left");self.state_badge=tk.Label(header,text="DRAFT",bg=COLORS["panel2"],fg=COLORS["text"],font=("Segoe UI Semibold",9),padx=14,pady=7);self.state_badge.pack(side="right");self.operation_status=ttk.Label(header,text="",style="Muted.TLabel");self.operation_status.pack(side="right",padx=14);self.content=ttk.Frame(outer);self.content.pack(fill="both",expand=True,padx=28,pady=(8,26))

    def _clear(self):
        for widget in self.content.winfo_children():widget.destroy()

    def _show(self,name:str):
        self._clear();self.page_title.configure(text=name)
        for item,button in self.nav.items():button.configure(bg=COLORS["panel2"] if item==name else COLORS["sidebar"],fg=COLORS["text"] if item==name else COLORS["muted"])
        pages={"Boas-vindas":self._onboarding,"Visão geral":self._overview,"Laboratório da cobra":self._snake_lab,"Simulador de eventos":self._simulator,"Jogo e calibração":self._game_calibration,"Perfis e configuração":self._profiles,"Diagnóstico":self._diagnostics,"Logs":self._logs};pages.get(name,self._overview)()

    def _card(self,parent,title:str,subtitle:str=""):
        card=ttk.Frame(parent,style="Panel.TFrame",padding=18);ttk.Label(card,text=title,style="Section.TLabel").pack(anchor="w")
        if subtitle:ttk.Label(card,text=subtitle,style="Muted.TLabel",background=COLORS["panel"],wraplength=820,justify="left").pack(anchor="w",pady=(5,14))
        return card

    def _onboarding(self):
        card=self._card(self.content,"Preparação segura","Tudo que não exige o jogo comercial já pode ser ensaiado agora.");card.pack(fill="both",expand=True)
        steps=(("1  Robô da cobra","Uma única cobra contínua, protegida por rotas matemáticas e sem reinício automático."),("2  Presentes simulados","Gifts de 1, 10 e 30 maçãs; a cobra cresce somente quando come."),("3  Arena 3D própria","O painel abre, pausa e encerra o jogo pelo bridge local do LiveLoop."),("4  TikTok por último","A fonte autorizada substituirá o simulador sem alterar as regras do jogo."))
        for title,body in steps:
            row=ttk.Frame(card,style="Panel.TFrame",padding=(0,10));row.pack(fill="x");ttk.Label(row,text=title,background=COLORS["panel"],font=("Segoe UI Semibold",11)).pack(anchor="w");ttk.Label(row,text=body,style="Muted.TLabel",background=COLORS["panel"],wraplength=820,justify="left").pack(anchor="w",pady=(3,0))
        actions=ttk.Frame(card,style="Panel.TFrame");actions.pack(anchor="w",pady=(24,0));ttk.Button(actions,text="Ativar arena 3D",style="Accent.TButton",command=self._activate_local_studio).pack(side="left");ttk.Button(actions,text="Continuar só no simulador",command=self._complete_onboarding).pack(side="left",padx=(10,0))

    def _complete_onboarding(self):self.core.db.set_setting("onboarding_complete",True);self.core.db.audit("onboarding","completed");self._show("Visão geral")

    def _overview(self):
        intro=self._card(self.content,"Arena operacional","O painel controla a arena 3D local; TikTok e transmissão externa continuam desligados.");intro.pack(fill="x");status=ttk.Frame(intro,style="Panel.TFrame");status.pack(fill="x");tk.Label(status,text="ARENA 3D E ROBÔ: PRONTOS PARA CONTROLE",bg=COLORS["panel2"],fg=COLORS["green"],font=("Segoe UI Semibold",9),padx=12,pady=7).pack(side="left")
        actions=ttk.Frame(intro,style="Panel.TFrame");actions.pack(fill="x",pady=(18,0));self.open_game_btn=ttk.Button(actions,text="Abrir jogo",style="Accent.TButton",command=self._open_game);self.open_game_btn.pack(side="left");self.start_btn=ttk.Button(actions,text="Iniciar sessão",command=self._start);self.start_btn.pack(side="left",padx=(8,0));self.pause_btn=ttk.Button(actions,text="Pausar",command=self._pause);self.pause_btn.pack(side="left",padx=8);self.stop_btn=ttk.Button(actions,text="Encerrar",style="Danger.TButton",command=self._stop);self.stop_btn.pack(side="left");self._sync_session_buttons()
        row=ttk.Frame(self.content);row.pack(fill="x",pady=16);self.metric_labels={}
        for index,(key,label) in enumerate((("score","Pontuação simulada"),("queue","Eventos na fila"),("events","Eventos processados"))):
            card=self._card(row,label);card.pack(side="left",fill="both",expand=True,padx=(0 if index==0 else 6,0));value=ttk.Label(card,text="0",style="Section.TLabel",font=("Segoe UI Semibold",28));value.pack(anchor="w");self.metric_labels[key]=value
        feed=self._card(self.content,"Atividade recente");feed.pack(fill="both",expand=True);self.feed=tk.Listbox(feed,bg=COLORS["panel"],fg=COLORS["muted"],selectbackground=COLORS["panel2"],borderwidth=0,highlightthickness=1,highlightcolor=COLORS["blue"],highlightbackground=COLORS["panel"],font=("Consolas",10));self.feed.pack(fill="both",expand=True);self._add_feed("Pronto para executar o preflight local.")

    def _simulator(self):
        card=self._card(self.content,"Enviar evento de teste","O evento percorre a mesma fila, prioridade, cooldown e reação usados por uma integração autorizada futura.");card.pack(fill="x");grid=ttk.Frame(card,style="Panel.TFrame");grid.pack(fill="x")
        for column,label in enumerate(("Presente","Espectador","Quantidade")):ttk.Label(grid,text=label,background=COLORS["panel"]).grid(row=0,column=column,sticky="w",padx=(12 if column else 0,0))
        self.gift_var=tk.StringVar(value=next(iter(self.core.config["gifts"])));self.sender_var=tk.StringVar(value="viewer_01");self.quantity_var=tk.StringVar(value="1");ttk.Combobox(grid,textvariable=self.gift_var,values=list(self.core.config["gifts"]),state="readonly",width=24).grid(row=1,column=0,sticky="ew",pady=6);ttk.Entry(grid,textvariable=self.sender_var,width=26).grid(row=1,column=1,sticky="ew",padx=12,pady=6);ttk.Entry(grid,textvariable=self.quantity_var,width=12).grid(row=1,column=2,sticky="ew",padx=(12,0),pady=6);ttk.Button(grid,text="Simular presente",style="Accent.TButton",command=self._emit).grid(row=1,column=3,padx=(14,0));grid.columnconfigure(1,weight=1)
        info=self._card(self.content,"Mapeamentos ativos");info.pack(fill="both",expand=True,pady=16);columns=("gift","action","cooldown","priority","reaction");tree=ttk.Treeview(info,columns=columns,show="headings",height=10)
        for column,title in zip(columns,("Presente","Ação","Cooldown","Prioridade","Reação")):tree.heading(column,text=title)
        for column,width in zip(columns,(160,180,120,100,170)):tree.column(column,width=width)
        for gift,rule in self.core.config["gifts"].items():reaction=rule.get("reaction") or ("gift_high" if rule.get("priority",20)>=30 else "gift_low");tree.insert("","end",values=(gift,rule["action"],f'{rule.get("cooldown_ms",0)} ms',rule.get("priority",20),reaction))
        tree.pack(fill="both",expand=True)

    def _snake_lab(self):
        shell=ttk.Frame(self.content);shell.pack(fill="both",expand=True)
        stage=self._card(shell,"Robô da cobra","O robô alterna caça, enrolamento, exploração e fintas durante a mesma partida, mantendo o preenchimento denso e uma fuga calculada.");stage.pack(side="left",fill="both",expand=True,padx=(0,8))
        self.snake_canvas=tk.Canvas(stage,width=536,height=536,bg="#09111D",highlightthickness=1,highlightbackground=COLORS["border"]);self.snake_canvas.pack(fill="both",expand=True)
        controls=self._card(shell,"Controle e presentes","Até 35% do mapa, cada maçã cresce um segmento. Depois vale 5% e, acima de 70%, apenas 4% de um segmento.");controls.pack(side="left",fill="y",padx=(8,0));controls.configure(width=310)
        runbar=ttk.Frame(controls,style="Panel.TFrame");runbar.pack(fill="x");self.snake_run_button=ttk.Button(runbar,text="Iniciar robô",style="Accent.TButton",command=self._toggle_snake);self.snake_run_button.pack(side="left",fill="x",expand=True);ttk.Button(runbar,text="1 passo",command=self._step_snake).pack(side="left",padx=(8,0))
        ttk.Button(controls,text="Reiniciar laboratório",command=self._reset_snake).pack(fill="x",pady=(8,18))
        ttk.Label(controls,text="Espectador",background=COLORS["panel"]).pack(anchor="w");self.snake_sender_var=tk.StringVar(value="viewer_01");ttk.Entry(controls,textvariable=self.snake_sender_var).pack(fill="x",pady=(4,10))
        for gift,label in (("Rose","Rose  ·  1 maçã"),("Heart Me","Heart Me  ·  10 maçãs"),("Doughnut","Doughnut  ·  30 maçãs")):
            ttk.Button(controls,text=label,command=lambda value=gift:self._send_snake_gift(value)).pack(fill="x",pady=4)
        metrics=ttk.Frame(controls,style="Panel.TFrame");metrics.pack(fill="x",pady=(18,8));self.snake_metric_labels={}
        for key,label in (("strategy_mode","Estratégia atual"),("strategy_switches","Trocas de estratégia"),("visual_risk_percent","Tensão visual"),("route_turns","Curvas do percurso"),("length","Comprimento"),("growth_rate_percent","Valor da próxima maçã"),("growth_progress_percent","Progresso do segmento"),("remaining_cells","Espaços restantes"),("collisions","Colisões")):
            row=ttk.Frame(metrics,style="Panel.TFrame");row.pack(fill="x",pady=2);ttk.Label(row,text=label,style="Muted.TLabel",background=COLORS["panel"]).pack(side="left");value=ttk.Label(row,text="—",background=COLORS["panel"],font=("Segoe UI Semibold",10));value.pack(side="right");self.snake_metric_labels[key]=value
        self.snake_growth_bar=ttk.Progressbar(metrics,maximum=100,mode="determinate");self.snake_growth_bar.pack(fill="x",pady=(8,2))
        self.snake_feedback=ttk.Label(controls,text="Pronto para simular presentes.",style="Muted.TLabel",background=COLORS["panel"],wraplength=280,justify="left");self.snake_feedback.pack(fill="x",pady=(12,0));self._draw_snake()

    def _toggle_snake(self):
        if self.core.snake.completed:
            self.snake_running=False
            if hasattr(self,"snake_feedback") and self.snake_feedback.winfo_exists():self.snake_feedback.configure(text="Tabuleiro completo. A cobra foi preservada; use Reiniciar laboratório para começar outra partida.")
            return
        self.snake_running=not self.snake_running
        if hasattr(self,"snake_run_button") and self.snake_run_button.winfo_exists():self.snake_run_button.configure(text="Pausar robô" if self.snake_running else "Iniciar robô",style="TButton" if self.snake_running else "Accent.TButton")
        if hasattr(self,"snake_feedback") and self.snake_feedback.winfo_exists():self.snake_feedback.configure(text="Robô em movimento." if self.snake_running else "Robô pausado.")

    def _step_snake(self):
        events=self.core.tick_snake();self._handle_snake_events(events);self._draw_snake()

    def _reset_snake(self):
        self.snake_running=False;self.core.reset_snake()
        if hasattr(self,"snake_run_button") and self.snake_run_button.winfo_exists():self.snake_run_button.configure(text="Iniciar robô",style="Accent.TButton",state="normal")
        if hasattr(self,"snake_feedback") and self.snake_feedback.winfo_exists():self.snake_feedback.configure(text="Laboratório reiniciado com um percurso orgânico seguro.")
        self._draw_snake()

    def _send_snake_gift(self,gift_name):
        sender=self.snake_sender_var.get().strip() if hasattr(self,"snake_sender_var") else "viewer"
        _,outcome=self.core.simulate_snake_gift(gift_name,sender or "viewer")
        if hasattr(self,"snake_feedback") and self.snake_feedback.winfo_exists():
            message="Tabuleiro já está completo; reinicie manualmente para uma nova partida." if outcome=="completed" else f"{gift_name} de {sender or 'viewer'}: {outcome}. Maçãs colocadas no mapa."
            self.snake_feedback.configure(text=message)
        self._draw_snake()

    def _snake_loop(self):
        if self.snake_running:
            try:self._handle_snake_events(self.core.tick_snake())
            except Exception as exc:
                self.snake_running=False
                if hasattr(self,"snake_feedback") and self.snake_feedback.winfo_exists():self.snake_feedback.configure(text=f"Robô interrompido: {exc}")
        self._draw_snake();self.after(self.snake_tick_ms,self._snake_loop)

    def _handle_snake_events(self,events):
        if not hasattr(self,"snake_feedback") or not self.snake_feedback.winfo_exists():return
        for event in events:
            if event.kind=="apple_eaten":
                if event.data["growth"]:
                    message=f'{event.data["sender"]}: maçã comida · cresceu 1 segmento · comprimento {event.data["new_length"]}'
                else:
                    value=round(event.data["growth_value"]*100);progress=round(event.data["growth_progress"]*100)
                    message=f'{event.data["sender"]}: maçã comida · +{value}% de segmento · acumulado {progress}%'
                self.snake_feedback.configure(text=message)
            elif event.kind=="board_completed":
                self.snake_running=False
                if hasattr(self,"snake_run_button") and self.snake_run_button.winfo_exists():self.snake_run_button.configure(text="Tabuleiro completo",state="disabled")
                self.snake_feedback.configure(text="100% preenchido pela mesma cobra. Ela permanece no tabuleiro e não reinicia automaticamente.")
            elif event.kind=="strategy_changed":
                self.snake_feedback.configure(text=f'Estratégia alterada: {event.data["current"]}. O caminho continua matematicamente protegido.')

    def _draw_snake(self):
        canvas=self.snake_canvas
        if not canvas or not canvas.winfo_exists():return
        canvas.delete("all");state=self.core.snake.snapshot();width=max(320,canvas.winfo_width());height=max(320,canvas.winfo_height());size=min((width-24)/self.core.snake.width,(height-24)/self.core.snake.height);ox=(width-size*self.core.snake.width)/2;oy=(height-size*self.core.snake.height)/2
        centers=[(ox+(cell.x+.5)*size,oy+(cell.y+.5)*size) for cell in self.core.snake.route.cells];centers.append(centers[0]);canvas.create_line(*[coordinate for point in centers for coordinate in point],fill="#263B51",width=max(1,int(size*.10)))
        for cell,apple in self.core.snake.apples.items():
            x=ox+(cell.x+.5)*size;y=oy+(cell.y+.5)*size;r=size*.25;canvas.create_oval(x-r,y-r,x+r,y+r,fill="#FB7185",outline="#FDE68A",width=1,tags=("apple",));canvas.create_line(x,y-r,x+size*.08,y-r-size*.12,fill="#86EFAC",width=2)
        body_centers=[(ox+(cell.x+.5)*size,oy+(cell.y+.5)*size) for cell in reversed(self.core.snake.body)]
        body_points=[coordinate for point in body_centers for coordinate in point]
        if len(body_centers)>1:
            canvas.create_line(*body_points,fill="#63106B",width=max(5,int(size*.92)),capstyle=tk.ROUND,joinstyle=tk.ROUND)
            canvas.create_line(*body_points,fill="#D946EF",width=max(4,int(size*.72)),capstyle=tk.ROUND,joinstyle=tk.ROUND)
        head=self.core.snake.body[0];hx=ox+(head.x+.5)*size;hy=oy+(head.y+.5)*size;hr=size*.40
        if state["visual_risk_percent"]>=65:
            glow=hr*1.28;danger="#FB7185" if state["visual_risk_percent"]<85 else "#EF4444";canvas.create_oval(hx-glow,hy-glow,hx+glow,hy+glow,outline=danger,width=3)
        canvas.create_oval(hx-hr,hy-hr,hx+hr,hy+hr,fill="#38BDF8",outline="#E0F2FE",width=2)
        if len(self.core.snake.body)>1:
            neck=self.core.snake.body[1];dx=head.x-neck.x;dy=head.y-neck.y;px=-dy;py=dx
            for side in (-1,1):
                ex=hx+dx*size*.16+px*side*size*.14;ey=hy+dy*size*.16+py*side*size*.14;er=size*.075
                canvas.create_oval(ex-er,ey-er,ex+er,ey+er,fill="#FFFFFF",outline="#D8F3FF",width=1)
                pr=er*.42;canvas.create_oval(ex+dx*er*.32-pr,ey+dy*er*.32-pr,ex+dx*er*.32+pr,ey+dy*er*.32+pr,fill="#0F172A",outline="")
        if hasattr(self,"snake_metric_labels"):
            for key,label in self.snake_metric_labels.items():
                if label.winfo_exists():label.configure(text=f'{state[key]:g}%' if key.endswith("_percent") else str(state[key]))
        if hasattr(self,"snake_growth_bar") and self.snake_growth_bar.winfo_exists():self.snake_growth_bar.configure(value=state["growth_progress_percent"])

    def _avatar(self):
        wrapper=ttk.Frame(self.content);wrapper.pack(fill="both",expand=True);preview_card=self._card(wrapper,"Humano de balaclava","Ativo original LiveLoop. O GLB contém rig e animações; as poses abaixo são usadas pelo overlay local.");preview_card.pack(side="left",fill="both",expand=True,padx=(0,8))
        self.avatar_image_label=tk.Label(preview_card,bg=COLORS["panel"],text="Carregando avatar…",fg=COLORS["muted"],compound="top");self.avatar_image_label.pack(fill="both",expand=True,pady=8)
        detail=self.core.avatar.snapshot();self._set_avatar_preview(detail);self.avatar_state_label=ttk.Label(preview_card,text=f'Reação atual: {detail["reaction"]} • animação {detail["animation"]}',style="Muted.TLabel",background=COLORS["panel"],wraplength=430);self.avatar_state_label.pack(anchor="w",pady=(8,0))
        controls=self._card(wrapper,"Testar reações discretas","Cada botão aciona o motor do avatar e atualiza o overlay. As reações voltam automaticamente ao idle.");controls.pack(side="left",fill="both",expand=True,padx=(8,0));reactions=(("idle","Idle"),("gift_low","Reconhecimento"),("gift_high","Surpresa leve"),("damage","Dano contido"),("victory","Comemoração curta"),("focus","Foco"))
        controls_grid=ttk.Frame(controls,style="Panel.TFrame");controls_grid.pack(fill="both",expand=True)
        for index,(reaction,label) in enumerate(reactions):ttk.Button(controls_grid,text=label,command=lambda value=reaction:self._preview_reaction(value)).grid(row=index//2,column=index%2,sticky="ew",padx=(0 if index%2==0 else 8,0),pady=6)
        controls_grid.columnconfigure(0,weight=1);controls_grid.columnconfigure(1,weight=1);ttk.Label(controls_grid,text="Nenhuma expressão exagerada, grito ou gesto agressivo foi incluído.",style="Muted.TLabel",background=COLORS["panel"],wraplength=420,justify="left").grid(row=4,column=0,columnspan=2,sticky="w",pady=(22,0))

    def _preview_reaction(self,reaction:str):
        try:
            state=self.core.preview_avatar_reaction(reaction)
            self._set_avatar_preview(state)
            if hasattr(self,"avatar_state_label"):self.avatar_state_label.configure(text=f'Reação atual: {state["reaction"]} • animação {state["animation"]}')
        except Exception as exc:messagebox.showerror("Reação indisponível",str(exc),parent=self)

    def _set_avatar_preview(self,state:dict):
        if not self.avatar_image_label or not self.avatar_image_label.winfo_exists():return
        relative=state.get("image","");path=self.core.avatar.asset_dir/relative if relative and self.core.avatar.asset_dir else None
        if not path or not path.is_file():
            fallback=self.core.config.get("avatar",{}).get("preview_path");path=self.core._resolve_app_path(fallback) if fallback else None
        if not path or not path.is_file():self.avatar_image_label.configure(image="",text="Prévia do avatar indisponível");return
        try:
            photo=tk.PhotoImage(file=str(path));factor=max(1,(photo.width()+329)//330,(photo.height()+459)//460);self.avatar_photo=photo.subsample(factor,factor);self.avatar_image_label.configure(image=self.avatar_photo,text="")
        except tk.TclError:self.avatar_image_label.configure(image="",text=str(path))

    def _game_calibration(self):
        current=GameCalibration.from_dict(self.core.config.get("game",{}).get("calibration"));status=self._card(self.content,"Estado da arena 3D","A arena própria do LiveLoop usa uma ponte local direta. Iniciar, pausar, retomar, encerrar e os eventos simulados chegam ao jogo sem automação por teclado.");status.pack(fill="x");tk.Label(status,text="ARENA 3D: INTEGRADA AO PAINEL",bg=COLORS["panel2"],fg=COLORS["green"],font=("Segoe UI Semibold",9),padx=12,pady=7).pack(anchor="w");ttk.Label(status,text="A calibração abaixo fica reservada para um jogo externo futuro; ela não é necessária para a Snake Arena.",style="Muted.TLabel",background=COLORS["panel"],wraplength=850,justify="left").pack(anchor="w",pady=(10,0))
        form=self._card(self.content,"Calibração preparada","Depois da compra, preencheremos a janela real, validaremos visão e só então liberaremos entrada. Modo seco permanece ligado por segurança.");form.pack(fill="both",expand=True,pady=(16,0));form_grid=ttk.Frame(form,style="Panel.TFrame");form_grid.pack(fill="both",expand=True);self.game_name_var=tk.StringVar(value=current.display_name);self.window_title_var=tk.StringVar(value=current.window_title);self.executable_var=tk.StringVar(value=current.executable_name);self.confidence_var=tk.StringVar(value=f"{current.confidence_threshold:.2f}");self.dry_run_var=tk.BooleanVar(value=current.dry_run)
        fields=(("Nome do jogo",self.game_name_var,"Ex.: At Light Speed"),("Título da janela",self.window_title_var,"Texto visível na barra da janela"),("Executável",self.executable_var,"Ex.: AtLightSpeed.exe"),("Confiança visual",self.confidence_var,"0,50 a 1,00"))
        for row,(label,variable,helper) in enumerate(fields):ttk.Label(form_grid,text=label,background=COLORS["panel"]).grid(row=row*2,column=0,sticky="w",pady=(7,2));ttk.Entry(form_grid,textvariable=variable,width=42).grid(row=row*2,column=1,sticky="ew",padx=(16,0),pady=(7,2));ttk.Label(form_grid,text=helper,style="Muted.TLabel",background=COLORS["panel"]).grid(row=row*2+1,column=1,sticky="w",padx=(16,0))
        ttk.Checkbutton(form_grid,text="Modo seco: registrar comandos sem enviar teclas",variable=self.dry_run_var).grid(row=8,column=0,columnspan=2,sticky="w",pady=(16,6));form_grid.columnconfigure(1,weight=1);actions=ttk.Frame(form_grid,style="Panel.TFrame");actions.grid(row=10,column=0,columnspan=2,sticky="ew",pady=(18,0));ttk.Button(actions,text="Salvar calibração",style="Accent.TButton",command=self._save_calibration).pack(side="left");ttk.Button(actions,text="Procurar janela",command=self._find_game_window).pack(side="left",padx=8);self.calibration_feedback=ttk.Label(actions,text="",style="Muted.TLabel",background=COLORS["panel"]);self.calibration_feedback.pack(side="left",padx=10)

    def _save_calibration(self):
        if self.core.state not in (SessionState.DRAFT,SessionState.COMPLETED,SessionState.FAILED):return messagebox.showinfo("Sessão em andamento","Encerre a sessão antes de alterar a calibração.",parent=self)
        try:
            confidence=float(self.confidence_var.get().replace(",","."));calibration=GameCalibration(game_id="pending" if not self.executable_var.get().strip() else "custom",display_name=self.game_name_var.get().strip() or "Jogo a configurar",window_title=self.window_title_var.get().strip(),executable_name=self.executable_var.get().strip(),dry_run=bool(self.dry_run_var.get()),input_enabled=False,confidence_threshold=confidence);problems=[item for item in calibration.validate() if "não informado" not in item]
            if problems:raise ValueError("; ".join(problems))
            profile=self.core.profiles.load(self.core.profile_id);profile["config"]["game"]["calibration"]=calibration.to_dict();self.core.profiles.save(self.core.profile_id,profile["name"],profile["config"]);self.core.activate_profile(self.core.profile_id);self.calibration_feedback.configure(text="Salva em modo seguro.")
        except Exception as exc:messagebox.showerror("Calibração inválida",str(exc),parent=self)

    def _find_game_window(self):
        title=self.window_title_var.get().strip()
        if not title:return messagebox.showinfo("Título necessário","Informe parte do título da janela do jogo.",parent=self)
        window=WindowsWindowLocator().find(title,self.executable_var.get().strip());self.calibration_feedback.configure(text=f"Encontrada: {window.title} • {window.region.width}×{window.region.height}" if window else "Janela não encontrada. O jogo pode estar fechado.")

    def _profiles(self):
        card=self._card(self.content,"Perfis","O perfil Arena 3D controla diretamente o jogo próprio do LiveLoop. TikTok e transmissão externa permanecem separados.");card.pack(fill="x");profile=self.core.profiles.load(self.core.profile_id);profiles=self.core.profiles.list();self.profile_names={row["name"]:row["id"] for row in profiles};picker=ttk.Frame(card,style="Panel.TFrame");picker.pack(fill="x");self.profile_var=tk.StringVar(value=profile["name"]);ttk.Combobox(picker,textvariable=self.profile_var,values=list(self.profile_names),state="readonly",width=28).pack(side="left");ttk.Button(picker,text="Ativar",command=self._activate_profile).pack(side="left",padx=8);ttk.Button(picker,text="Duplicar",command=self._duplicate_profile).pack(side="left");ttk.Button(picker,text="Ativar arena 3D",style="Accent.TButton",command=self._activate_local_studio).pack(side="right")
        secret=ttk.Frame(card,style="Panel.TFrame");secret.pack(fill="x",pady=(14,0));ttk.Label(secret,text="Senha local do OBS (DPAPI)",background=COLORS["panel"]).pack(side="left");self.obs_password=tk.StringVar();ttk.Entry(secret,textvariable=self.obs_password,show="•",width=28).pack(side="left",padx=12);ttk.Button(secret,text="Salvar senha",command=self._save_obs_secret).pack(side="left")
        cfg=self._card(self.content,"Configuração avançada","JSON editável para desenvolvimento. O aplicativo valida o esquema antes de salvar.");cfg.pack(fill="both",expand=True,pady=16);self.config_box=tk.Text(cfg,bg=COLORS["panel2"],fg=COLORS["text"],insertbackground=COLORS["text"],borderwidth=0,highlightthickness=2,highlightcolor=COLORS["blue"],highlightbackground=COLORS["panel2"],font=("Consolas",10),padx=12,pady=12);self.config_box.insert("1.0",json.dumps(profile["config"],indent=2,ensure_ascii=False));self.config_box.pack(fill="both",expand=True);bar=ttk.Frame(cfg,style="Panel.TFrame");bar.pack(fill="x",pady=(12,0));ttk.Button(bar,text="Salvar configuração",style="Accent.TButton",command=self._save_config).pack(side="right")

    def _diagnostics(self):
        card=self._card(self.content,"Preflight e saúde","F5 executa o preflight. Componentes pendentes por decisão externa são identificados sem serem mascarados como prontos.");card.pack(fill="x");buttons=ttk.Frame(card,style="Panel.TFrame");buttons.pack(fill="x");ttk.Button(buttons,text="Executar diagnóstico",style="Accent.TButton",command=self._run_diagnostics).pack(side="left");ttk.Button(buttons,text="Exportar backup",command=self._export_backup).pack(side="left",padx=8);self.diag_frame=ttk.Frame(self.content);self.diag_frame.pack(fill="both",expand=True,pady=16);self._render_diag()

    def _render_diag(self):
        if not hasattr(self,"diag_frame") or not self.diag_frame.winfo_exists():return
        for widget in self.diag_frame.winfo_children():widget.destroy()
        diagnostics=self.core.diagnostics();game_pending=diagnostics.get("game_target_status")=="awaiting_game";owned=diagnostics.get("game_target_status")=="owned_game";game_connected=diagnostics["game"].get("connected",False);items=[("Banco local",Path(diagnostics["database"]).exists(),diagnostics["database"],False),("Arena 3D LiveLoop",game_connected,diagnostics["game"].get("adapter","Bridge local") if owned else "Aguardando configuração",game_pending),("Ponte de controle",game_connected,"Conectada ao jogo" if game_connected else "Será conectada ao iniciar a arena",False),("Transmissão",diagnostics["stream"]["healthy"],diagnostics["stream"]["message"],False),("Fila de eventos",True,str(diagnostics["queue"]),False)];items.extend((item["component"],item["healthy"],item["message"],False) for item in diagnostics["robots"])
        for label,healthy,detail,pending in items:
            row=ttk.Frame(self.diag_frame,style="Panel.TFrame",padding=14);row.pack(fill="x",pady=3);badge="PENDENTE" if pending else ("OK" if healthy else "AGUARDANDO");badge_bg=COLORS["panel2"] if pending or not healthy else COLORS["green"];badge_fg=COLORS["amber"] if pending else ("#07130B" if healthy else COLORS["muted"]);tk.Label(row,text=badge,bg=badge_bg,fg=badge_fg,font=("Segoe UI Semibold",8),padx=9,pady=4).pack(side="left");ttk.Label(row,text=label,background=COLORS["panel"],font=("Segoe UI Semibold",10)).pack(side="left",padx=12);ttk.Label(row,text=detail,style="Muted.TLabel",background=COLORS["panel"],wraplength=560,justify="right").pack(side="right")

    def _logs(self):
        card=self._card(self.content,"Trilha de auditoria","Últimos 250 eventos locais. Segredos nunca são gravados nesta tabela.");card.pack(fill="both",expand=True);columns=("time","category","action","details");tree=ttk.Treeview(card,columns=columns,show="headings")
        for column,title in zip(columns,("Data/hora UTC","Categoria","Ação","Detalhes")):tree.heading(column,text=title)
        for column,width in zip(columns,(190,110,170,500)):tree.column(column,width=width)
        for row in self.core.db.query("SELECT created_at,category,action,details_json FROM audit_log ORDER BY id DESC LIMIT 250"):tree.insert("","end",values=(row["created_at"][:19].replace("T"," "),row["category"],row["action"],row["details_json"]))
        tree.pack(fill="both",expand=True)

    def _start(self):
        if self.busy:return
        def work():
            if self.core.state in (SessionState.COMPLETED,SessionState.FAILED):self.core.reset()
            self.core.start()
        self._run_background("Preparando módulos locais…",work)

    def _open_game(self):
        if self.busy:return
        self._run_background("Abrindo o jogo…",self.core.open_game,lambda:self._add_feed("Arena 3D aberta para visualização."))

    def _pause(self):
        try:
            if self.core.state is SessionState.LIVE:self.core.pause()
            elif self.core.state is SessionState.PAUSED:self.core.resume()
        except Exception as exc:messagebox.showerror("Ação indisponível",str(exc),parent=self)

    def _stop(self):
        active=self.core.state in (SessionState.LIVE,SessionState.DEGRADED,SessionState.PAUSED)
        if active and messagebox.askyesno("Encerrar sessão","Deseja encerrar a sessão atual?",parent=self):self.core.stop()

    def _emit(self):
        if self.core.state is not SessionState.LIVE:return messagebox.showinfo("Sessão inativa","Inicie o ensaio antes de simular eventos.",parent=self)
        try:self.core.simulate(self.gift_var.get(),self.sender_var.get().strip() or "viewer",max(1,int(self.quantity_var.get())))
        except ValueError:messagebox.showerror("Quantidade inválida","Informe um número inteiro positivo.",parent=self)

    def _run_diagnostics(self):
        if self.busy:return
        self._run_background("Verificando todos os módulos…",lambda:self.core.preflight() if self.core.state is SessionState.DRAFT else None,self._render_diag)

    def _export_backup(self):
        path=filedialog.asksaveasfilename(parent=self,title="Salvar backup do LiveLoop",defaultextension=".db",filetypes=[("Banco SQLite","*.db")])
        if path:
            try:self.core.db.backup_to(Path(path));self.core.db.audit("database","backup_created",{"path":str(path)});messagebox.showinfo("Backup concluído","O banco foi copiado com consistência.",parent=self)
            except Exception as exc:messagebox.showerror("Falha no backup",str(exc),parent=self)

    def _save_config(self):
        if self.core.state not in (SessionState.DRAFT,SessionState.COMPLETED,SessionState.FAILED):return messagebox.showinfo("Sessão em andamento","Encerre a sessão antes de alterar o perfil.",parent=self)
        try:config=json.loads(self.config_box.get("1.0",tk.END));profile=self.core.profiles.load(self.core.profile_id);self.core.profiles.save(self.core.profile_id,profile["name"],config);self.core.activate_profile(self.core.profile_id);messagebox.showinfo("Configuração salva","O perfil foi validado e reaplicado.",parent=self)
        except (ValueError,json.JSONDecodeError) as exc:messagebox.showerror("Configuração inválida",str(exc),parent=self)

    def _save_obs_secret(self):
        value=self.obs_password.get()
        if not value:return messagebox.showerror("Senha vazia","Informe a senha configurada no OBS.",parent=self)
        try:self.core.secrets.set("obs_password",value);self.obs_password.set("");self.core.db.audit("security","obs_secret_updated");messagebox.showinfo("Senha protegida","Senha do OBS protegida para este usuário do Windows.",parent=self)
        except Exception as exc:messagebox.showerror("Não foi possível proteger a senha",str(exc),parent=self)

    def _activate_profile(self):
        profile_id=self.profile_names.get(self.profile_var.get())
        if profile_id:
            try:self.core.activate_profile(profile_id);self._show("Visão geral")
            except Exception as exc:messagebox.showerror("Não foi possível ativar",str(exc),parent=self)

    def _activate_local_studio(self):
        if self.core.state not in (SessionState.DRAFT,SessionState.COMPLETED,SessionState.FAILED):return messagebox.showinfo("Sessão em andamento","Encerre a sessão antes de preparar o estúdio.",parent=self)
        try:
            name="Arena 3D LiveLoop";config=self.core.profiles.snake_arena_config();existing=next((row for row in self.core.profiles.list() if row["name"]==name),None)
            if existing:profile_id=existing["id"];self.core.profiles.save(profile_id,name,config)
            else:profile_id=self.core.profiles.create(name,config)
            self.core.activate_profile(profile_id);self.core.db.set_setting("onboarding_complete",True);self.core.db.audit("studio","owned_snake_arena_ready",{"profile_id":profile_id});self._show("Visão geral");messagebox.showinfo("Arena preparada","O painel agora abre, pausa, retoma e encerra a arena 3D. TikTok continua desligado.",parent=self)
        except Exception as exc:messagebox.showerror("Não foi possível preparar",str(exc),parent=self)

    def _ensure_owned_arena_profile(self):
        if self.core.config.get("game",{}).get("target_status")=="owned_game":
            self.core.db.set_setting("onboarding_complete",True);return
        try:
            name="Arena 3D LiveLoop";config=self.core.profiles.snake_arena_config();existing=next((row for row in self.core.profiles.list() if row["name"]==name),None)
            if existing:profile_id=existing["id"];self.core.profiles.save(profile_id,name,config)
            else:profile_id=self.core.profiles.create(name,config)
            self.core.activate_profile(profile_id);self.core.db.set_setting("onboarding_complete",True);self.core.db.audit("studio","owned_snake_arena_auto_activated",{"profile_id":profile_id})
        except Exception as exc:self.core.db.audit("studio","owned_snake_arena_activation_failed",{"error":str(exc)})

    def _duplicate_profile(self):
        name=simpledialog.askstring("Duplicar perfil","Nome do novo perfil:",parent=self)
        if not name:return
        try:self.core.profiles.create(name,self.core.profiles.load(self.core.profile_id)["config"]);self._show("Perfis e configuração")
        except ValueError as exc:messagebox.showerror("Não foi possível criar",str(exc),parent=self)

    def _poll(self):
        while True:
            try:kind,payload=self.events.get_nowait()
            except queue.Empty:break
            if kind=="state":self._set_state(payload);self._add_feed(f"Estado alterado para {payload}")
            elif kind=="gift":self._add_feed(f'{payload["gift"]} de {payload["sender"]}: {payload["outcome"]}')
            elif kind=="avatar" and hasattr(self,"avatar_state_label") and self.avatar_state_label.winfo_exists():self._set_avatar_preview(payload);self.avatar_state_label.configure(text=f'Reação atual: {payload["reaction"]} • animação {payload["animation"]}')
            elif kind=="health" and not payload.healthy:self._add_feed(f"Falha em {payload.component}: {payload.message}")
        self.after(120,self._poll)

    def _set_state(self,state):self.state_badge.configure(text=state,bg=STATE_COLORS.get(state,COLORS["panel2"]),fg="#07130B" if state in STATE_COLORS else COLORS["text"]);self._sync_session_buttons()
    def _run_background(self,label,operation,on_success=None):
        self._set_busy(True,label)
        def runner():
            try:operation();self.after(0,lambda:self._finish_background(on_success,None))
            except Exception as exc:self.after(0,lambda error=exc:self._finish_background(on_success,error))
        threading.Thread(target=runner,daemon=True,name="liveloop-ui-operation").start()
    def _finish_background(self,on_success,error):
        self._set_busy(False,"")
        if error:messagebox.showerror("A operação não foi concluída",str(error),parent=self)
        elif on_success:on_success()
    def _set_busy(self,busy,label):self.busy=busy;self.operation_status.configure(text=label);self._sync_session_buttons()
    def _sync_session_buttons(self):
        if not hasattr(self,"start_btn"):return
        active=self.core.state in (SessionState.LIVE,SessionState.DEGRADED,SessionState.PAUSED);self.open_game_btn.configure(state="disabled" if self.busy else "normal");self.start_btn.configure(state="disabled" if active or self.busy else "normal");self.pause_btn.configure(state="normal" if not self.busy and self.core.state in (SessionState.LIVE,SessionState.PAUSED) else "disabled",text="Retomar" if self.core.state is SessionState.PAUSED else "Pausar");self.stop_btn.configure(state="normal" if active and not self.busy else "disabled")
    def _add_feed(self,text):
        if hasattr(self,"feed") and self.feed.winfo_exists():self.feed.insert(0,text);self.feed.delete(100,tk.END)
    def _refresh_metrics(self):
        if hasattr(self,"metric_labels") and all(item.winfo_exists() for item in self.metric_labels.values()):
            diagnostics=self.core.diagnostics();self.metric_labels["score"].configure(text=str(diagnostics["game"].get("score",0)));self.metric_labels["queue"].configure(text=str(diagnostics["queue"]));count=self.core.db.query("SELECT COUNT(*) AS n FROM gift_events")[0]["n"];self.metric_labels["events"].configure(text=str(count))
        self.after(500,self._refresh_metrics)
    def _close(self):
        try:self.core.close()
        finally:self.destroy()

def main(open_game=False):
    app=LiveLoopApp()
    if open_game:app.after(700,app._open_game)
    app.mainloop()
