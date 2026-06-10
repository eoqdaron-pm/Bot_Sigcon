import customtkinter as ctk
from tkinter import filedialog
import threading
import queue
import time
import os
from dotenv import load_dotenv
import pandas as pd
from data_reader import load_data, log_error_in_excel, log_status_in_excel
from EmpenhoSigcon_bot import EmpenhoSigcon_bot
from LiquidacaoSigcon_bot import LiquidacaoSigcon_bot
from PagamentoSigcon_bot import PagamentoSigcon_bot

# Configuração global de aparência
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SIGCON RPA - Governo MT")
        self.geometry("1000x650")
        
        # Carregar dotenv se existir
        load_dotenv()
        self.default_excel = os.getenv("EXCEL_PATH", "")
        self.default_user = os.getenv("SIGCON_USER", "")
        self.default_pass = os.getenv("SIGCON_PASS", "")

        # Fila de comunicação entre a GUI (Interface) e a Thread do Robô
        self.command_queue = queue.Queue()
        self.bot_thread = None
        self.is_running = False

        self.build_ui()

    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================== PAINEL ESQUERDO (CONFIG) ==================
        self.left_frame = ctk.CTkFrame(self, width=300, corner_radius=0)
        self.left_frame.grid(row=0, column=0, sticky="nsew")
        self.left_frame.grid_rowconfigure(8, weight=1)

        self.logo_label = ctk.CTkLabel(self.left_frame, text="SIGCON Bot", font=ctk.CTkFont(size=24, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(30, 20))

        # File Selection
        self.file_btn = ctk.CTkButton(self.left_frame, text="📁 Procurar Planilha", command=self.select_file)
        self.file_btn.grid(row=1, column=0, padx=20, pady=5)
        
        self.file_label = ctk.CTkLabel(self.left_frame, text=os.path.basename(self.default_excel) if self.default_excel else "Nenhuma planilha...", font=ctk.CTkFont(size=11), text_color="gray")
        self.file_label.grid(row=2, column=0, padx=20, pady=(0, 20))
        self.selected_file = self.default_excel

        # Credentials
        self.user_entry = ctk.CTkEntry(self.left_frame, placeholder_text="Usuário (CPF)")
        self.user_entry.grid(row=3, column=0, padx=20, pady=10)
        if self.default_user: self.user_entry.insert(0, self.default_user)

        self.pass_entry = ctk.CTkEntry(self.left_frame, placeholder_text="Senha", show="*")
        self.pass_entry.grid(row=4, column=0, padx=20, pady=10)
        if self.default_pass: self.pass_entry.insert(0, self.default_pass)

        # Mode / Action Buttons
        self.btn_empenhar = ctk.CTkButton(self.left_frame, text="▶ EMPENHAR", font=ctk.CTkFont(weight="bold"), fg_color="#3498db", hover_color="#2980b9", command=lambda: self.start_bot("empenho"))
        self.btn_empenhar.grid(row=5, column=0, padx=20, pady=(10, 5), sticky="ew")

        self.btn_liquidar = ctk.CTkButton(self.left_frame, text="▶ LIQUIDAR", font=ctk.CTkFont(weight="bold"), fg_color="#9b59b6", hover_color="#8e44ad", command=lambda: self.start_bot("liquidacao"))
        self.btn_liquidar.grid(row=6, column=0, padx=20, pady=5, sticky="ew")

        self.btn_pagar = ctk.CTkButton(self.left_frame, text="▶ PAGAR", font=ctk.CTkFont(weight="bold"), fg_color="#e67e22", hover_color="#d35400", command=lambda: self.start_bot("pagamento"))
        self.btn_pagar.grid(row=7, column=0, padx=20, pady=5, sticky="ew")

        # Run All Button
        self.run_all_btn = ctk.CTkButton(self.left_frame, text="⚡ EXECUTAR LANÇAMENTOS", font=ctk.CTkFont(weight="bold"), fg_color="#27ae60", hover_color="#219653", command=lambda: self.start_bot("todos"))
        self.run_all_btn.grid(row=8, column=0, padx=20, pady=(20, 30), sticky="ew")

        # ================== PAINEL DIREITO (LOGS) ==================
        self.right_frame = ctk.CTkFrame(self, corner_radius=0)
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.right_frame.grid_rowconfigure(0, weight=1)
        self.right_frame.grid_columnconfigure(0, weight=1)

        # Console Textbox
        self.textbox = ctk.CTkTextbox(self.right_frame, font=ctk.CTkFont(family="Consolas", size=13))
        self.textbox.grid(row=0, column=0, sticky="nsew", padx=10, pady=(10, 5))
        self.textbox.insert("0.0", "Bem-vindo ao SIGCON Bot!\nConfigure os parâmetros à esquerda e clique em Iniciar.\n")
        
        # Pause Controls
        self.ctrl_frame = ctk.CTkFrame(self.right_frame, height=60, fg_color="transparent")
        self.ctrl_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(5, 10))
        self.ctrl_frame.grid_columnconfigure((0,1,2,3), weight=1)

        self.btn_continue = ctk.CTkButton(self.ctrl_frame, text="✓ INSERIR (Continuar)", font=ctk.CTkFont(weight="bold"), fg_color="#2980b9", state="disabled", command=lambda: self.send_command("enter"))
        self.btn_continue.grid(row=0, column=0, padx=5, pady=5, sticky="ew")
        
        self.btn_auto = ctk.CTkButton(self.ctrl_frame, text="▶ PLAY (Auto)", font=ctk.CTkFont(weight="bold"), text_color="white", fg_color="#27ae60", hover_color="#219653", state="disabled", command=self.toggle_play_pause)
        self.btn_auto.grid(row=0, column=1, padx=5, pady=5, sticky="ew")

        self.btn_lock = ctk.CTkButton(self.ctrl_frame, text="🔓 Destravar", font=ctk.CTkFont(weight="bold"), fg_color="#7f8c8d", hover_color="#95a5a6", state="disabled", command=self.toggle_lock)
        self.btn_lock.grid(row=0, column=2, padx=5, pady=5, sticky="ew")
        
        self.btn_stop = ctk.CTkButton(self.ctrl_frame, text="⏹ PARAR (Stop)", font=ctk.CTkFont(weight="bold"), fg_color="#c0392b", hover_color="#e74c3c", state="disabled", command=self.force_stop)
        self.btn_stop.grid(row=0, column=3, padx=5, pady=5, sticky="ew")

        # Progress Bar
        self.progress_frame = ctk.CTkFrame(self.right_frame, fg_color="transparent")
        self.progress_frame.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))
        self.progress_frame.grid_columnconfigure(0, weight=1)
        
        self.progress_bar = ctk.CTkProgressBar(self.progress_frame)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=5)
        self.progress_bar.set(0)
        
        self.progress_label = ctk.CTkLabel(self.progress_frame, text="Progresso: 0 / 0", font=ctk.CTkFont(size=12, weight="bold"))
        self.progress_label.grid(row=0, column=1, padx=10)

    def select_file(self):
        filepath = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if filepath:
            self.selected_file = filepath
            self.file_label.configure(text=os.path.basename(filepath))

    def log(self, message):
        # Envia a atualização de texto para a thread da UI de forma segura
        self.after(0, self._append_log, message)

    def _append_log(self, message):
        self.textbox.insert("end", message + "\n")
        self.textbox.see("end")

    def update_progress(self, current, total):
        self.after(0, self._set_progress, current, total)

    def _set_progress(self, current, total):
        if total > 0:
            self.progress_bar.set(current / total)
            self.progress_label.configure(text=f"Progresso: {current} / {total}")

    def ui_callback(self, action):
        if action == "PAUSE_READY":
            self.btn_continue.configure(state="normal")
            self.btn_auto.configure(state="normal", text="▶ PLAY (Auto)", fg_color="#27ae60", hover_color="#219653")
            self.btn_lock.configure(state="normal")
            self.bell()

    def _disable_controls(self):
        self.btn_continue.configure(state="disabled")
        self.btn_auto.configure(state="disabled")
        self.btn_lock.configure(state="disabled")
        self.btn_stop.configure(state="disabled")

    def send_command(self, cmd):
        self.btn_continue.configure(state="disabled")
        self.command_queue.put(cmd)

    def toggle_play_pause(self):
        if not self.is_running or not hasattr(self, 'current_bot'):
            return
            
        is_auto = getattr(self.current_bot, 'auto_continue', False)
        if is_auto:
            self.current_bot.auto_continue = False
            self.log("\n[PAUSE] O robô vai pausar no próximo registro ou ao terminar a ação atual.")
            self.btn_auto.configure(text="▶ PLAY (Auto)", fg_color="#27ae60", hover_color="#219653")
        else:
            self.current_bot.auto_continue = True
            self.btn_auto.configure(text="⏸ PAUSAR", fg_color="#e67e22", hover_color="#d35400")
            self.command_queue.put("tudo")

    def toggle_lock(self):
        if not hasattr(self, 'current_bot') or not self.current_bot: return
        is_locked = getattr(self.current_bot, 'is_clicks_locked', True)
        if is_locked:
            self.command_queue.put("unlock")
            self.btn_lock.configure(text="🔒 Travar Navegador", fg_color="#c0392b", hover_color="#e74c3c")
        else:
            self.command_queue.put("lock")
            self.btn_lock.configure(text="🔓 Destravar", fg_color="#7f8c8d", hover_color="#95a5a6")

    def force_stop(self):
        self.stop_requested = True
        self.log("\n[!!!] SINAL DE PARADA RECEBIDO! Interrompendo imediatamente...")
        self._disable_controls()
        self.command_queue.put("stop")
        if hasattr(self, 'current_bot') and self.current_bot:
            try:
                self.current_bot.close()
            except:
                pass

    def start_bot(self, mode):
        if self.is_running:
            return
            
        if not self.selected_file or not os.path.exists(self.selected_file):
            self.log("\n[ERRO] Selecione uma planilha de Origem válida primeiro.")
            return
            
        user = self.user_entry.get()
        password = self.pass_entry.get()
        if not user or not password:
            self.log("\n[ERRO] Usuário e senha são obrigatórios.")
            return

        self.is_running = True
        self.stop_requested = False
        self.btn_empenhar.configure(state="disabled")
        self.btn_liquidar.configure(state="disabled")
        self.btn_pagar.configure(state="disabled")
        self.run_all_btn.configure(state="disabled", text="Executando...")
        self.btn_stop.configure(state="normal") # Deixa o Stop habilitado o tempo todo durante a execução!
        self.textbox.delete("0.0", "end")
        self.log(f"=== INICIANDO ROBÔ ({mode.upper()}) ===")
        
        # Iniciar a thread do robô em background
        self.bot_thread = threading.Thread(target=self.bot_workflow, args=(self.selected_file, user, password, mode))
        self.bot_thread.daemon = True
        self.bot_thread.start()

    def bot_workflow(self, excel_path, user, password, mode):
        try:
            self.log(f"Carregando planilha: {os.path.basename(excel_path)}")
            df = load_data(excel_path)
            if df.empty:
                self.log("Planilha vazia ou com erro de leitura.")
                return
                
            self.log(f"Foram encontradas {len(df)} linhas para processar.")
            total_linhas = len(df)
            self.update_progress(0, total_linhas)
            
            # Variáveis para compartilhamento de sessão
            shared_pw = None
            shared_browser = None
            shared_page = None
            is_logged_in = False

            if mode in ["todos", "empenho"]:
                self.log("\n--- INICIANDO FASE DE EMPENHO ---")
                bot_emp = EmpenhoSigcon_bot(excel_path, user, password, logger=self.log, command_queue=self.command_queue, ui_callback=self.ui_callback)
                self.current_bot = bot_emp
                try:
                    bot_emp.start(shared_pw, shared_browser, shared_page)
                    shared_pw = bot_emp.playwright
                    shared_browser = bot_emp.browser
                    shared_page = bot_emp.page
                    
                    bot_emp.login(skip_login=is_logged_in)
                    is_logged_in = True
                    
                    sucessos = 0
                    erros = 0
                    for index, row in df.iterrows():
                        if getattr(self, 'stop_requested', False):
                            self.log("Parada solicitada. Abortando iterações restantes...")
                            return
                        self.update_progress(index + 1, total_linhas)
                        status_emp = str(row.get('Status Empenho', '')).strip()
                        if status_emp.lower().startswith('concluído'):
                            self.log(f"Pulando linha {index+2}: Empenho já concluído.")
                            continue
                        elif status_emp != '' and status_emp.lower() != 'nan':
                            self.log(f"Pulando linha {index+2}: Status Empenho não está vazio (apague o erro para tentar novamente).")
                            continue
                            
                        try:
                            sucesso, msg = bot_emp.fill_form(row)
                            if msg == "STOP_BOT":
                                self.log("Execução de empenho interrompida pelo botão STOP.")
                                return
                            
                            if msg.startswith("SKIPPED_DYNAMIC|"):
                                novo_objeto = msg.split("|", 1)[1]
                                sucessos += 1
                                # Atualiza a planilha no Excel
                                log_status_in_excel(excel_path, index, "Objeto", novo_objeto, is_error=False)
                                log_status_in_excel(excel_path, index, "Status Empenho", "Concluído (Já existia no site)", is_error=False)
                                # Atualiza o DataFrame em memória para que Liquidação e Pagamento usem o objeto correto!
                                df.at[index, 'Objeto'] = novo_objeto
                                df.at[index, 'Status Empenho'] = "Concluído (Já existia no site)"
                                continue
                                
                            if msg == "SKIPPED":
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Empenho", "Concluído (Já existia no site)", is_error=False)
                                df.at[index, 'Status Empenho'] = "Concluído (Já existia no site)"
                                continue
                                
                            if sucesso:
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Empenho", "Concluído", is_error=False)
                                df.at[index, 'Status Empenho'] = "Concluído"
                            else:
                                log_status_in_excel(excel_path, index, "Status Empenho", f"Erro: {msg}", is_error=True)
                                df.at[index, 'Status Empenho'] = f"Erro: {msg}"
                                erros += 1
                                try:
                                    bot_emp.page.goto(bot_emp.target_url)
                                    bot_emp.page.wait_for_load_state("networkidle")
                                except:
                                    pass
                        except Exception as e:
                            self.log(f"Erro empenho linha {index+2}: {e}")
                            log_status_in_excel(excel_path, index, "Status Empenho", f"Erro Fatal: {e}", is_error=True)
                            erros += 1
                            try:
                                bot_emp.page.goto(bot_emp.target_url)
                                bot_emp.page.wait_for_load_state("networkidle")
                            except:
                                pass
                    self.log(f"\n[FIM EMPENHO] Sucessos: {sucessos}, Erros: {erros}")
                finally:
                    if mode != "todos":
                        bot_emp.close()

            if mode in ["todos", "liquidacao"]:
                self.log("\n--- INICIANDO FASE DE LIQUIDAÇÃO ---")
                bot_liq = LiquidacaoSigcon_bot(excel_path, user, password, logger=self.log, command_queue=self.command_queue, ui_callback=self.ui_callback)
                self.current_bot = bot_liq
                try:
                    bot_liq.start(shared_pw, shared_browser, shared_page)
                    shared_pw = bot_liq.playwright
                    shared_browser = bot_liq.browser
                    shared_page = bot_liq.page
                    
                    bot_liq.login(skip_login=is_logged_in)
                    is_logged_in = True
                    
                    sucessos = 0
                    erros = 0
                    for index, row in df.iterrows():
                        if getattr(self, 'stop_requested', False):
                            self.log("Parada solicitada. Abortando iterações restantes...")
                            return
                        self.update_progress(index + 1, total_linhas)
                        status_liq = str(row.get('Status Liquidação', '')).strip()
                        if status_liq.lower().startswith('concluído'):
                            self.log(f"Pulando linha {index+2}: Liquidação já concluída.")
                            continue
                        elif status_liq != '' and status_liq.lower() != 'nan':
                            self.log(f"Pulando linha {index+2}: Status Liquidação não está vazio (apague o erro para tentar novamente).")
                            continue
                            
                        status_emp_prev = str(row.get('Status Empenho', '')).strip().lower()
                        if not status_emp_prev.startswith('concluído'):
                            self.log(f"Pulando linha {index+2}: Requisito pendente. Empenho não está Concluído.")
                            continue
                            
                        try:
                            sucesso, msg = bot_liq.fill_form(row)
                            if msg == "STOP_BOT":
                                self.log("Execução de liquidação interrompida pelo botão STOP.")
                                return
                            if msg == "SKIPPED":
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Liquidação", "Concluído (Já existia no site)", is_error=False)
                                df.at[index, 'Status Liquidação'] = "Concluído (Já existia no site)"
                                continue
                                
                            if sucesso:
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Liquidação", "Concluído", is_error=False)
                                df.at[index, 'Status Liquidação'] = "Concluído"
                            else:
                                log_status_in_excel(excel_path, index, "Status Liquidação", f"Erro: {msg}", is_error=True)
                                df.at[index, 'Status Liquidação'] = f"Erro: {msg}"
                                erros += 1
                                try:
                                    bot_liq.page.goto(bot_liq.target_url)
                                    bot_liq.page.wait_for_load_state("networkidle")
                                except:
                                    pass
                        except Exception as e:
                            self.log(f"Erro liquidação linha {index+2}: {e}")
                            log_status_in_excel(excel_path, index, "Status Liquidação", f"Erro Fatal: {e}", is_error=True)
                            erros += 1
                            try:
                                bot_liq.page.goto(bot_liq.target_url)
                                bot_liq.page.wait_for_load_state("networkidle")
                            except:
                                pass
                    self.log(f"\n[FIM LIQUIDAÇÃO] Sucessos: {sucessos}, Erros: {erros}")
                finally:
                    if mode != "todos":
                        bot_liq.close()

            if mode in ["todos", "pagamento"]:
                self.log("\n--- INICIANDO FASE DE PAGAMENTO ---")
                bot_pag = PagamentoSigcon_bot(excel_path, user, password, logger=self.log, command_queue=self.command_queue, ui_callback=self.ui_callback)
                self.current_bot = bot_pag
                try:
                    bot_pag.start(shared_pw, shared_browser, shared_page)
                    shared_pw = bot_pag.playwright
                    shared_browser = bot_pag.browser
                    shared_page = bot_pag.page
                    
                    bot_pag.login(skip_login=is_logged_in)
                    is_logged_in = True
                    sucessos = 0
                    erros = 0
                    for index, row in df.iterrows():
                        if getattr(self, 'stop_requested', False):
                            self.log("Parada solicitada. Abortando iterações restantes...")
                            return
                        self.update_progress(index + 1, total_linhas)
                        status_pag = str(row.get('Status Pagamento', '')).strip()
                        if status_pag.lower().startswith('concluído'):
                            self.log(f"Pulando linha {index+2}: Pagamento já concluído.")
                            continue
                        elif status_pag != '' and status_pag.lower() != 'nan':
                            self.log(f"Pulando linha {index+2}: Status Pagamento não está vazio (apague o erro para tentar novamente).")
                            continue
                            
                        status_liq_prev = str(row.get('Status Liquidação', '')).strip().lower()
                        if not status_liq_prev.startswith('concluído'):
                            self.log(f"Pulando linha {index+2}: Requisito pendente. Liquidação não está Concluída.")
                            continue
                            
                        try:
                            sucesso, msg = bot_pag.fill_form(row)
                            if msg == "STOP_BOT":
                                self.log("Execução de pagamento interrompida pelo botão STOP.")
                                return
                            if msg == "SKIPPED":
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Pagamento", "Concluído (Já existia no site)", is_error=False)
                                df.at[index, 'Status Pagamento'] = "Concluído (Já existia no site)"
                                continue
                                
                            if sucesso:
                                sucessos += 1
                                log_status_in_excel(excel_path, index, "Status Pagamento", "Concluído", is_error=False)
                                df.at[index, 'Status Pagamento'] = "Concluído"
                            else:
                                log_status_in_excel(excel_path, index, "Status Pagamento", f"Erro: {msg}", is_error=True)
                                df.at[index, 'Status Pagamento'] = f"Erro: {msg}"
                                erros += 1
                                try:
                                    bot_pag.page.goto(bot_pag.target_url)
                                    bot_pag.page.wait_for_load_state("networkidle")
                                except:
                                    pass
                        except Exception as e:
                            self.log(f"Erro pagamento linha {index+2}: {e}")
                            log_status_in_excel(excel_path, index, "Status Pagamento", f"Erro Fatal: {e}", is_error=True)
                            erros += 1
                            try:
                                bot_pag.page.goto(bot_pag.target_url)
                                bot_pag.page.wait_for_load_state("networkidle")
                            except:
                                pass
                                
                    self.log(f"\n[Pagamento Concluído] Sucessos: {sucessos} | Erros: {erros}")
                except Exception as e:
                    self.log(f"Erro crítico no Pagamento: {e}")
                finally:
                    if mode != "todos":
                        bot_pag.close()

            if mode == "todos":
                if shared_browser:
                    try:
                        shared_browser.close()
                    except:
                        pass
                if shared_pw:
                    try:
                        shared_pw.stop()
                    except:
                        pass

            self.log("\n=== EXECUÇÃO FINALIZADA COM SUCESSO ===")
            
        except Exception as e:
            self.log(f"\n[ERRO FATAL] Ocorreu um erro que paralisou a thread principal: {e}")
        finally:
            self.after(0, self._finish_run)

    def _finish_run(self):
        self.is_running = False
        self.btn_empenhar.configure(state="normal")
        self.btn_liquidar.configure(state="normal")
        self.btn_pagar.configure(state="normal")
        self.run_all_btn.configure(state="normal", text="⚡ EXECUTAR LANÇAMENTOS")
        self._disable_controls()

if __name__ == "__main__":
    app = App()
    app.mainloop()
