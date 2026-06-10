import os
import time
import math
import pandas as pd
from playwright.sync_api import sync_playwright

class LiquidacaoSigcon_bot:
    def __init__(self, excel_path, user, password, logger=None, command_queue=None, ui_callback=None):
        self.excel_path = excel_path
        self.user = user
        self.password = password
        self.target_url = "https://sigcon.seplan.mt.gov.br/index_.php?operacao=Exibir&serv=convenio/plano_trabalho_prop&modulo=liquidacao&grupo=execucao&conv_id=22260023#menu"
        self.playwright = None
        self.browser = None
        self.page = None
        self.auto_continue = False
        self.logger = logger
        self.command_queue = command_queue
        self.ui_callback = ui_callback

    def log(self, msg):
        if self.logger:
            self.logger(str(msg))
        else:
            print(str(msg))

    def start(self, shared_pw=None, shared_browser=None, shared_page=None):
        if shared_pw and shared_browser and shared_page:
            self.playwright = shared_pw
            self.browser = shared_browser
            self.page = shared_page
        else:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(headless=False, slow_mo=500)
            self.page = self.browser.new_page()
        
        def handle_dialog(dialog):
            self.log(f"\n[ALERTA DO SISTEMA] Pop-up detectado: {dialog.message}")
            self.page.last_alert_message = dialog.message
            try:
                dialog.accept()
            except:
                pass
            
        if not getattr(self.page, 'dialog_handler_attached', False):
            self.page.on("dialog", handle_dialog)
            self.page.dialog_handler_attached = True

    def login(self, skip_login=False):
        if skip_login:
            self.log("Sessão já aberta detectada. Redirecionando para o formulário...")
            self.page.goto(self.target_url)
            self.page.wait_for_load_state("networkidle")
            return
            
        self.log("Acessando portal de convênios...")
        self.page.goto("https://www.convenios.mt.gov.br")
        self.log("Buscando botão de acesso (Governo MT)...")
        try:
            self.page.locator('.service-icon.icon-mt-governo').first.click()
            self.page.wait_for_load_state("networkidle")
        except Exception as e:
            self.log(f"Erro ao clicar no ícone de acesso: {e}")

        self.log("Tentando localizar campos de login e senha...")
        try:
            self.page.locator('#usuario').fill(self.user)
            self.page.locator('#senha').fill(self.password)
            self.page.wait_for_timeout(500)
            
            self.page.locator('#botao_ok').click()
        except Exception as e:
            self.log(f"Erro no auto-login: {e}")

        self.log("Aguardando 10 segundos para processamento do login no sistema...")
        self.page.wait_for_timeout(10000)
        
        self.log("SE O PREENCHIMENTO FALHOU, POR FAVOR PREENCHA MANUALMENTE AGORA NA TELA DO NAVEGADOR!")
        self.page.wait_for_timeout(5000)

        self.log("Acessando a página alvo do formulário de LIQUIDAÇÃO...")
        self.page.goto(self.target_url)
        self.page.wait_for_load_state("networkidle")

    def load_existing_records(self):
        self.log("Lendo registros existentes na tela (Scraping)...")
        try:
            # Limita a busca exclusivamente à tabela correta de lançamentos
            tabela_xpath = '/html/body/a/table[2]/tbody/tr[1]/td/table/tbody/tr[2]/td/form/table//tr'
            linhas = self.page.locator(f'xpath={tabela_xpath}').all_inner_texts()
            self.existing_rows = [linha.upper() for linha in linhas]
            self.log(f"Foram identificados {len(self.existing_rows)} registros visíveis.")
        except Exception as e:
            self.log(f"Aviso: Não foi possível extrair a tabela: {e}")
            self.existing_rows = []

    def is_nan(self, val):
        if val is None:
            return True
        if pd.isna(val):
            return True
        if str(val).strip().lower() == 'nan':
            return True
        return False

    def lock_clicks(self):
        self.is_clicks_locked = True
        try:
            self.page.evaluate('''
                if (!document.getElementById("bot-warning-banner")) {
                    let banner = document.createElement("div");
                    banner.id = "bot-warning-banner";
                    banner.innerHTML = "⚠️ ROBÔ TRABALHANDO - NÃO CLIQUE NA TELA ⚠️";
                    banner.style.cssText = "position: fixed; top: 0; left: 0; width: 100vw; background: #e74c3c; color: white; text-align: center; font-weight: bold; font-size: 20px; padding: 10px; z-index: 999999; pointer-events: none; box-shadow: 0 4px 6px rgba(0,0,0,0.3);";
                    document.body.appendChild(banner);
                }
            ''')
        except: pass

    def unlock_clicks(self):
        self.is_clicks_locked = False
        try:
            self.page.evaluate('''
                let banner = document.getElementById("bot-warning-banner");
                if (banner) {
                    banner.remove();
                }
            ''')
        except: pass

    def match_dinamico(self, nome_excel, texto_linha):
        nome_excel = str(nome_excel).strip().upper()
        if not nome_excel:
            return False
        
        if nome_excel in texto_linha:
            return True
            
        palavras = [p for p in nome_excel.split() if p not in ['DE', 'DA', 'DO', 'DOS', 'DAS', 'E']]
        if len(palavras) >= 2:
            primeiro_segundo = f"{palavras[0]} {palavras[1]}"
            if primeiro_segundo in texto_linha:
                return True
            primeiro_ultimo = f"{palavras[0]} {palavras[-1]}"
            if primeiro_ultimo in texto_linha:
                return True
                
        return False

    def match_objeto_dinamico(self, objeto_excel, texto_linha):
        objeto_excel = str(objeto_excel).strip().upper()
        if not objeto_excel: return False
        
        # 1. Correspondência exata truncada
        if objeto_excel[:45].strip() in texto_linha:
            return True
            
        # 2. Quebra do Objeto: "Processo - Natureza - Favorecido"
        if "-" in objeto_excel:
            partes = [p.strip() for p in objeto_excel.split('-')]
            if len(partes) >= 3:
                processo = partes[0]
                natureza = partes[1]
                favorecido = " ".join(partes[2:])
                
                if processo in texto_linha and natureza in texto_linha:
                    if self.match_dinamico(favorecido, texto_linha):
                        return True
                        
        return False

    def format_money(self, value):
        if self.is_nan(value):
            return "0,00"
            
        v_str = str(value).replace("R$", "").strip()
        if "," in v_str:
            v_str = v_str.replace(".", "")
            v_str = v_str.replace(",", ".")
            
        try:
            return f"{float(v_str):.2f}".replace('.', ',')
        except:
            return str(value)

    def format_date(self, value):
        if self.is_nan(value): return ""
        v_str = str(value).strip()
        if len(v_str) >= 10 and len(v_str.split()[0].split('-')) == 3:
            parts = v_str.split()[0].split('-')
            if len(parts[0]) == 4:
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
        return v_str

    def format_document(self, value):
        if self.is_nan(value): return ""
        v_str = str(value).strip()
        if v_str.endswith('.0'):
            v_str = v_str[:-2]
        return v_str

    def fill_form(self, row):
        # Garante que a tela sempre esteja travada no inicio do laco automatico
        self.lock_clicks()

        if not hasattr(self, 'existing_rows'):
            self.load_existing_records()
            
        favorecido_excel = str(row.get('Favorecido', '')).strip().upper()
        valor_excel = self.format_money(row.get('Valor'))
        
        # Formatar a data de liquidação (Data de Pagamento)
        data_liq_bruta = row.get('Data de Pagamento')
        data_liq_str = ""
        if not self.is_nan(data_liq_bruta):
            if hasattr(data_liq_bruta, 'strftime'):
                data_liq_str = data_liq_bruta.strftime("%d/%m/%Y")
            else:
                data_liq_str = str(data_liq_bruta).strip()
                
        # Validador Web: Checar na tabela de liquidações já existentes
        # Como a tabela não exibe o 'Objeto', cruzamos Favorecido + Data + Valor para garantir unicidade
        if favorecido_excel and data_liq_str:
            for linha_site in self.existing_rows:
                if self.match_dinamico(favorecido_excel, linha_site) and data_liq_str in linha_site:
                    # Se valor_excel for vazio ignora o check de valor, mas se tiver, tem que casar.
                    if not valor_excel or valor_excel in linha_site:
                        self.log(f"Validador Web: Liquidação de '{favorecido_excel}' na data '{data_liq_str}' com valor {valor_excel} já consta na tela principal. Pulando.")
                        return True, "SKIPPED"

        self.log(f"Preenchendo registro para {row.get('Favorecido', '')}...")
        
        # 1. Clicar no botão NOVO REGISTRO (ou navegar diretamente para evitar falhas)
        try:
            if "conv_id=" in self.target_url:
                conv_id = self.target_url.split("conv_id=")[1].split("&")[0].split("#")[0]
                inserir_url = f"https://sigcon.seplan.mt.gov.br/index_.php?operacao=Inserir&serv=convenio/liquidacao&conv_id={conv_id}"
                self.page.goto(inserir_url)
                self.log("Navegou diretamente para a tela de Novo Registro (Liquidação)!")
            else:
                # Tenta o link exato
                btn_novo = self.page.locator('a[href*="serv=convenio/liquidacao"]').filter(has_text="Novo Registro")
                if btn_novo.count() == 0:
                    btn_novo = self.page.locator('a:has(img[src*="btn_add"])').filter(has_text="Novo Registro")
                
                if btn_novo.count() > 0 and btn_novo.first.is_visible(timeout=3000):
                    btn_novo.first.evaluate("el => el.click()")
                    self.log("Clicou no botão Novo Registro (Liquidação) com sucesso!")
                else:
                    self.page.locator('img[alt="Novo Registro"]').first.evaluate("el => el.click()")
        except Exception as e:
            self.log(f"Aviso na abertura da tela de Novo Registro: {e}")
            
        self.log("Aguardando o carregamento da lista de empenhos pendentes...")
        self.page.wait_for_timeout(3000)

        # 2. Procurar pelo Objeto na nova tela
        objeto_excel = str(row.get('Objeto', '')).strip()
        form_aberto = False
        
        if objeto_excel:
            for tentativa in range(3):
                try:
                    linha_obj = self.page.locator(f'tr:has-text("{objeto_excel}")').first
                    if linha_obj.is_visible(timeout=3000):
                        # Como o usuário instruiu: clicar EXATAMENTE sobre o texto localizado do Objeto
                        # Isso evita clicar no nome do Favorecido ou CNPJ (que podem ser links para outras páginas)
                        elemento_clique = linha_obj.get_by_text(objeto_excel).first
                        
                        if elemento_clique.count() > 0:
                            # Clica no centro do texto (seja um <td> com onclick, ou um <a>)
                            elemento_clique.click()
                        else:
                            # Fallback caso o get_by_text não encontre devido a formatação
                            linha_obj.locator(f'text="{objeto_excel}"').first.click()
                                
                        self.log(f"Clicou no registro exato do Objeto: {objeto_excel[:50]}...")
                        form_aberto = True
                        break
                    else:
                        self.log(f"Objeto não visível. Aguardando mais um pouco... (tentativa {tentativa+1})")
                        self.page.wait_for_timeout(2000)
                except Exception as e:
                    self.log(f"Erro ao tentar localizar o objeto: {e}")
                    self.page.wait_for_timeout(2000)
        else:
            self.log("A coluna Objeto está vazia na planilha, não é possível localizar na tela.")
            return False, "Objeto vazio na planilha"

        if not form_aberto:
            return False, "Não foi possível abrir o formulário de Liquidação (Objeto não encontrado na lista)."

        self.log("Aguardando 3s para carregamento do formulário de liquidação...")
        self.page.wait_for_timeout(3000)

        def safe_fill(name, value):
            if not self.is_nan(value):
                try:
                    self.page.locator(f'[name="{name}"]').fill(str(value), timeout=3000)
                except Exception as e:
                    self.log(f"Aviso: erro ao preencher {name}: {e}")

        data_liq = row.get('Data de Pagamento')
        if not self.is_nan(data_liq):
            safe_fill("liq_data", self.format_date(data_liq))

        try:
            documento = row.iloc[11]
            if not self.is_nan(documento):
                doc_str = str(documento).strip()
                self.page.locator(f'input[name="liq_tit_credito"][value="{doc_str}"]').first.check(timeout=3000)
        except Exception as e:
            self.log(f"Aviso ao selecionar tipo de documento: {e}")

        data_doc = row.get('Data de Empenho')
        if not self.is_nan(data_doc):
            safe_fill("liq_doc_data", self.format_date(data_doc))

        safe_fill("liq_doc_numero", row.get('Nº do Empenho', row.get('N\u00ba do Empenho')))

        objeto_val = row.get('Objeto')
        if not self.is_nan(objeto_val):
            try:
                self.page.locator('textarea[name="liq_doc_objeto"]').fill(str(objeto_val), timeout=3000)
            except:
                pass

        safe_fill("liq_doc_valor", self.format_money(row.get('Valor')))

        # PAUSA DE TESTE
        if getattr(self, 'auto_continue', False):
            self.log(f"\n[AUTO LIQUIDAÇÃO] Registro de {row.get('Favorecido', '')} preenchido. Inserindo automaticamente...")
        else:
            self.log(f"\n[PAUSA LIQUIDAÇÃO] Registro de {row.get('Favorecido', '')} preenchido.")
            if self.command_queue and self.ui_callback:
                self.ui_callback("PAUSE_READY")
                self.log("Aguardando comando do usuário na interface...")
                
                while True:
                    comando = self.command_queue.get()
                    if comando in ['stop', 'sair', 'q']:
                        return False, "STOP_BOT"
                    elif comando == 'unlock':
                        self.unlock_clicks()
                        self.log("Navegação DESTRAVADA! Você pode clicar no formulário.")
                    elif comando == 'lock':
                        self.lock_clicks()
                        self.log("Navegação TRAVADA.")
                    elif comando in ['tudo', 'all', 'a', 'continuar', 'auto']:
                        self.auto_continue = True
                        self.log("Modo automático ativado!")
                        self.lock_clicks()
                        break
                    elif comando == 'enter':
                        self.lock_clicks()
                        break
            else:
                comando = input(">>> ENTER: Inserir | 'tudo': Inserir autom. | 'stop': Parar robô <<< : ").strip().lower()
                if comando in ['stop', 'sair', 'q']:
                    return False, "STOP_BOT"
                elif comando in ['tudo', 'all', 'a', 'continuar', 'auto']:
                    self.auto_continue = True
                    self.log("Modo automático ativado! O robô não vai mais pausar.")
        # Inserir
        self.page.last_alert_message = None
        try:
            self.page.locator('input[name="Inserir"], input[type="button"][value="Inserir"], button:has-text("Inserir")').first.click()
        except:
            pass
            
        self.page.wait_for_timeout(2000)
        
        last_alert = getattr(self.page, 'last_alert_message', None)
        if last_alert:
            msg = last_alert
            self.page.last_alert_message = None
            self.log(f"O lançamento falhou com a mensagem: {msg}")
            return False, msg
            
        try:
            self.page.wait_for_load_state("networkidle", timeout=3000)
        except:
            pass
            
        return True, "Sucesso"

    def close(self):
        try:
            if self.browser:
                self.browser.close()
                self.browser = None
            if self.playwright:
                self.playwright.stop()
                self.playwright = None
        except:
            pass
