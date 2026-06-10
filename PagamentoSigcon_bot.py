import os
import time
import math
import pandas as pd
from playwright.sync_api import sync_playwright

class PagamentoSigcon_bot:
    def __init__(self, excel_path, user, password, logger=None, command_queue=None, ui_callback=None):
        self.excel_path = excel_path
        self.user = user
        self.password = password
        self.target_url = "https://sigcon.seplan.mt.gov.br/index_.php?operacao=Exibir&serv=convenio/plano_trabalho_prop&modulo=pagamento&grupo=execucao&conv_id=22260023#menu"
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
            self.page.locator('.service-icon.icon-mt-governo, .icon-mt-governo').first.click()
            self.page.wait_for_load_state("networkidle")
            self.page.wait_for_timeout(3000)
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

        self.log("Acessando a página alvo do formulário...")
        self.page.goto(self.target_url)
        self.page.wait_for_load_state("networkidle")

    def load_existing_records(self):
        self.log("Lendo registros existentes na tela (Scraping)...")
        try:
            # Limita a busca exclusivamente à tabela correta de lançamentos
            tabela_xpath = '/html/body/a/table[2]/tbody/tr/td/table/tbody/tr[2]/td/table[2]//tr'
            linhas = self.page.locator(f'xpath={tabela_xpath}').all_inner_texts()
            self.existing_rows = [linha.upper() for linha in linhas]
            self.log(f"Foram identificados {len(self.existing_rows)} registros visíveis.")
        except Exception as e:
            self.log(f"Aviso: Não foi possível extrair a tabela: {e}")
            self.existing_rows = []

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

    def fill_form(self, row):
        # Garante que a tela sempre esteja travada no inicio do laco automatico
        self.lock_clicks()

        # SEGURANÇA: Garante que cada iteração comece na tela principal de pagamentos
        try:
            current_url = self.page.url
            if "operacao=Exibir&serv=convenio/plano_trabalho_prop" not in current_url:
                self.log("Retornando para a tela principal de pagamentos...")
                self.page.goto(self.target_url)
                self.page.wait_for_load_state("networkidle")
        except:
            pass

        if not hasattr(self, 'existing_rows'):
            self.load_existing_records()
            
        favorecido_excel = str(row.get('Favorecido', '')).strip().upper()
        objeto_excel = str(row.get('Objeto', '')).strip().upper()
                
        # Validador Web: Checar na tabela de pagamentos já efetuados pelo OBJETO
        if objeto_excel:
            for linha_site in self.existing_rows:
                if self.match_objeto_dinamico(objeto_excel, linha_site):
                    self.log(f"Validador Web: Pagamento referente ao objeto '{objeto_excel[:40]}...' já consta na tela principal. Pulando.")
                    return True, "SKIPPED"

        self.log(f"Preenchendo registro para {row.get('Favorecido', '')}...")
        
        # 1. Identificar o botão add e aguardar 3s
        form_aberto = False
        for tentativa in range(3):
            try:
                # Tenta localizar o link/botão "Novo Pagamento"
                btn_novo = self.page.locator('a[href*="operacao=Inserir&serv=convenio/pgto"], img[src*="btn_add"]').first
                if btn_novo.is_visible(timeout=2000):
                    btn_novo.click(force=True)
                    form_aberto = True
                    break
            except:
                pass
            self.page.wait_for_timeout(2000)
            
        if not form_aberto:
            return False, "Não foi possível abrir a tela de Novo Pagamento."
            
        self.page.wait_for_timeout(3000)

        # 2. Procurar na página a correspondência de Favorecido, Data e Valor
        favorecido_excel = str(row.get('Favorecido', '')).strip().upper()
        # Conforme sua orientação: a data do SIGCON refere-se à Data de Empenho
        data_planilha = self.format_date(row.get('Data de Empenho', ''))
            
        valor_planilha = self.format_money(row.get('Valor'))
        
        self.log(f"Buscando o favorecido {favorecido_excel} (Data: {data_planilha} | Valor: {valor_planilha}) na lista...")
        self.page.wait_for_timeout(1000)

        item_selecionado = False
        motivo_falha = "Favorecido não consta na lista de pagamentos pendentes."
        try:
            linhas = self.page.locator('table tr').all()
            for linha in linhas:
                texto_linha = linha.inner_text().upper().replace(".", "")
                # Ignora a linha de cabeçalho da pesquisa que tem "LOCALIZAR"
                if "LOCALIZAR" in texto_linha or "EMPENHO" in texto_linha and "FAVORECIDO:" in texto_linha:
                    continue
                    
                if favorecido_excel in texto_linha:
                    # Exigência estrita: OBRIGA que a Data E o Valor estejam presentes na mesma linha
                    # para evitar selecionar parcelas repetidas ou de outros meses
                    if data_planilha and valor_planilha and data_planilha in texto_linha and valor_planilha in texto_linha:
                        self.log(f"Linha correta encontrada! Data: {data_planilha} | Valor: {valor_planilha}")
                        
                        # Código EXATO de clique que rodava até a semana passada:
                        linha.locator('td').first.click(force=True)
                            
                        item_selecionado = True
                        break
                    else:
                        motivo_falha = f"Divergência de Data ({data_planilha}) ou Valor ({valor_planilha}) nas linhas encontradas com esse favorecido."
        except Exception as e:
            self.log(f"Erro crítico ao processar a tabela de documentos: {e}")
            motivo_falha = f"Erro no sistema: {e}"
            
        if not item_selecionado:
            return False, f"Seleção falhou: {motivo_falha}"
                
        # Aguardar o formulário de pagamento realmente abrir!
        try:
            self.page.wait_for_selector('input[name="finalidade"]', timeout=10000)
        except:
            return False, "O formulário de Pagamento não carregou após clicar no documento."
        
        self.page.wait_for_timeout(1000)
        
        # 3. Preencher formulário com as opções exigidas
        try:
            self.log("Selecionando finalidade: Pagamento do Fornecedor")
            finalidade_radio = self.page.locator('input[name="finalidade"][value="fornecedor"]')
            if finalidade_radio.is_visible():
                finalidade_radio.check()
                self.page.wait_for_timeout(1000) # Pode causar recarregamento
                
            self.log("Selecionando tipo documento: Transferência")
            tipo_radio = self.page.locator('input[name="cpg_tipo"][value="Transferência"]')
            if tipo_radio.is_visible():
                tipo_radio.check()
                
            # Preencher campos texto baseados no HTML real
            val_doc = row.get('Nº do Empenho', '')
            if not self.is_nan(val_doc):
                numero_doc = str(val_doc)
                try:
                    self.page.locator('input[name="cpg_nr_doc"]').fill(numero_doc)
                except Exception as e:
                    self.log(f"Aviso: Não foi possível preencher Número Documento: {e}")
                
            val_data = row.get('Data de Pagamento', '')
            if not self.is_nan(val_data):
                data_pag = self.format_date(val_data)
                try:
                    self.page.locator('input[name="cpg_data"]').fill(data_pag)
                except Exception as e:
                    self.log(f"Aviso: Não foi possível preencher Data de Pagamento: {e}")
                    
            val_valor = row.get('Valor', '')
            if not self.is_nan(val_valor):
                valor_pag = self.format_money(val_valor)
                try:
                    self.page.locator('input[name="cpg_valor"]').fill(valor_pag)
                except Exception as e:
                    self.log(f"Aviso: Não foi possível preencher o Valor: {e}")
                
        except Exception as e:
            self.log(f"Aviso no preenchimento do formulário de pagamento: {e}")

        # PAUSA
        if getattr(self, 'auto_continue', False):
            self.log(f"\n[AUTO] Registro de {row.get('Favorecido', '')} preenchido. Inserindo automaticamente...")
        else:
            self.log(f"\n[PAUSA] Registro de {row.get('Favorecido', '')} preenchido.")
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
            self.log(f"O lançamento falhou: {msg}")
            
            try:
                self.page.locator('input[type="reset"], input[value="Limpa"], button:has-text("Limpa")').first.click()
                self.page.wait_for_timeout(1000)
            except:
                pass
                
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
