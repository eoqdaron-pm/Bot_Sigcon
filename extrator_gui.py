import customtkinter as ctk
from tkinter import filedialog
import threading
import os
from dotenv import load_dotenv

# Importar o extrator (agora ele rodará de forma independente)
from ExtratorProcessos_bot import ExtratorProcessos_bot

# Configuração global de aparência
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class ExtratorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("SIGCON Extrator IA - Governo MT")
        self.geometry("800x500")
        
        load_dotenv()
        self.default_excel = os.getenv("EXCEL_PATH", "")
        self.default_api_key = os.getenv("GEMINI_API_KEY", "")

        self.is_running = False
        self.build_ui()

    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================== PAINEL ESQUERDO (CONFIG) ==================
        self.left_frame = ctk.CTkFrame(self, width=250, corner_radius=0)
        self.left_frame.grid(row=0, column=0, sticky="nsew")
        self.left_frame.grid_rowconfigure(6, weight=1)

        self.logo_label = ctk.CTkLabel(self.left_frame, text="Leitor de Processos", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(30, 20))

        # API Key
        self.api_key_entry = ctk.CTkEntry(self.left_frame, placeholder_text="Chave API Gemini", show="*")
        self.api_key_entry.grid(row=1, column=0, padx=20, pady=10)
        if self.default_api_key: self.api_key_entry.insert(0, self.default_api_key)

        # Planilha
        self.file_btn = ctk.CTkButton(self.left_frame, text="📁 Procurar Planilha", command=self.select_file)
        self.file_btn.grid(row=2, column=0, padx=20, pady=5)
        
        self.file_label = ctk.CTkLabel(self.left_frame, text=os.path.basename(self.default_excel) if self.default_excel else "Nenhuma planilha...", font=ctk.CTkFont(size=11), text_color="gray")
        self.file_label.grid(row=3, column=0, padx=20, pady=(0, 10))
        self.selected_file = self.default_excel

        # Pasta PDFs
        self.folder_btn = ctk.CTkButton(self.left_frame, text="📂 Pasta de PDFs", command=self.select_folder)
        self.folder_btn.grid(row=4, column=0, padx=20, pady=5)
        
        self.folder_label = ctk.CTkLabel(self.left_frame, text="Nenhuma pasta...", font=ctk.CTkFont(size=11), text_color="gray")
        self.folder_label.grid(row=5, column=0, padx=20, pady=(0, 20))
        self.selected_folder = ""

        # Botão Extrair
        self.btn_extrair = ctk.CTkButton(self.left_frame, text="🤖 EXTRAIR DADOS", font=ctk.CTkFont(weight="bold"), fg_color="#c0392b", hover_color="#a11b1b", command=self.start_extraction)
        self.btn_extrair.grid(row=6, column=0, padx=20, pady=(20, 5), sticky="ew")

        # Botão Parar
        self.btn_parar = ctk.CTkButton(self.left_frame, text="⏹ PARAR", font=ctk.CTkFont(weight="bold"), fg_color="#34495e", hover_color="#2c3e50", state="disabled", command=self.force_stop)
        self.btn_parar.grid(row=7, column=0, padx=20, pady=(5, 30), sticky="ew")

        # ================== PAINEL DIREITO (LOGS) ==================
        self.right_frame = ctk.CTkFrame(self, corner_radius=0)
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.right_frame.grid_rowconfigure(0, weight=1)
        self.right_frame.grid_columnconfigure(0, weight=1)

        self.textbox = ctk.CTkTextbox(self.right_frame, font=ctk.CTkFont(family="Consolas", size=13))
        self.textbox.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.textbox.insert("0.0", "Bem-vindo ao Extrator de Processos com Inteligência Artificial!\nEste app lê PDFs de processos e insere os dados na planilha.\n\nPreencha os dados à esquerda e clique em Extrair Dados.\n")

    def select_file(self):
        filepath = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
        if filepath:
            self.selected_file = filepath
            self.file_label.configure(text=os.path.basename(filepath))

    def select_folder(self):
        folderpath = filedialog.askdirectory(title="Selecione a pasta com os processos em PDF")
        if folderpath:
            self.selected_folder = folderpath
            self.folder_label.configure(text=os.path.basename(folderpath))

    def log(self, message):
        self.after(0, self._append_log, message)

    def _append_log(self, message):
        self.textbox.insert("end", message + "\n")
        self.textbox.see("end")

    def start_extraction(self):
        if self.is_running:
            return
            
        api_key = self.api_key_entry.get().strip()
        if not api_key:
            self.log("\n[ERRO] Insira a Chave API do Gemini para usar a IA.")
            return
            
        # Salva a chave no arquivo .env para que já venha preenchida da próxima vez
        try:
            import dotenv
            env_file = os.path.join(os.path.dirname(__file__), ".env")
            if not os.path.exists(env_file):
                open(env_file, 'w').close()
            dotenv.set_key(env_file, "GEMINI_API_KEY", api_key)
        except Exception as e:
            self.log(f"Aviso: Não foi possível salvar a chave de API permanentemente: {e}")
            
        if not self.selected_file or not os.path.exists(self.selected_file):
            self.log("\n[ERRO] Selecione uma planilha válida para receber os dados.")
            return
            
        if not self.selected_folder or not os.path.exists(self.selected_folder):
            self.log("\n[ERRO] Selecione a pasta contendo os arquivos PDF.")
            return

        self.is_running = True
        self.btn_extrair.configure(state="disabled", text="Extraindo...")
        self.btn_parar.configure(state="normal", text="⏹ PARAR E FECHAR")
        self.textbox.delete("0.0", "end")
        self.log("=== INICIANDO EXTRATOR (IA) ===")
        
        thread = threading.Thread(target=self.run_bot, args=(api_key, self.selected_file, self.selected_folder))
        thread.daemon = True
        thread.start()

    def run_bot(self, api_key, excel_path, folder_path):
        try:
            self.bot = ExtratorProcessos_bot(folder_path, excel_path, api_key, logger=self.log)
            self.bot.start_extraction()
            self.log("\n=== EXTRAÇÃO FINALIZADA COM SUCESSO ===")
            if hasattr(self.bot, 'stop_requested') and self.bot.stop_requested:
                self.log("Fechando a janela em instantes...")
                import time
                time.sleep(2)
                self.after(0, self.destroy)
        except Exception as e:
            self.log(f"\n[ERRO FATAL]: {e}")
        finally:
            self.after(0, self._finish_run)

    def force_stop(self):
        self.log("\n[!!!] SINAL DE PARADA! O robô vai concluir o arquivo atual, salvar a planilha e encerrar o programa...")
        self.btn_parar.configure(state="disabled", text="Parando...")
        if hasattr(self, 'bot') and self.bot:
            self.bot.stop_requested = True

    def _finish_run(self):
        self.is_running = False
        self.btn_extrair.configure(state="normal", text="🤖 EXTRAIR DADOS")
        self.btn_parar.configure(state="disabled", text="⏹ PARAR")

if __name__ == "__main__":
    app = ExtratorApp()
    app.mainloop()
