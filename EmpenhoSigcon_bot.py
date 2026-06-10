import os
import time
import math
import re
import pandas as pd
from playwright.sync_api import sync_playwright

class EmpenhoSigcon_bot:
    def __init__(self, excel_path, user, password, logger=None, command_queue=None, ui_callback=None):
        self.excel_path = excel_path
        self.user = user
        self.password = password
        self.target_url = "https://sigcon.seplan.mt.gov.br/index_.php?operacao=Exibir&serv=convenio/plano_trabalho_prop&modulo=empenho&grupo=execucao&conv_id=22260023&saldo=ok#menu"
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
            
            # Clica no botão de login usando o ID exato passado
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
            # Limita a busca exclusivamente à tabela correta de lançamentos para evitar falsos positivos
            tabela_xpath = '/html/body/a/table[2]/tbody/tr[1]/td/table/tbody/tr[2]/td/table[4]//tr'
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
        # Se o pandas leu como float, termina em .0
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
        if not nome_excel: return False
        
        if nome_excel in texto_linha: return nome_excel
            
        palavras = [p for p in nome_excel.split() if p not in ['DE', 'DA', 'DO', 'DOS', 'DAS', 'E']]
        if len(palavras) >= 2:
            primeiro_segundo = f"{palavras[0]} {palavras[1]}"
            if primeiro_segundo in texto_linha: return primeiro_segundo
            
            primeiro_ultimo = f"{palavras[0]} {palavras[-1]}"
            if primeiro_ultimo in texto_linha: return primeiro_ultimo
                
        return False

    def match_objeto_dinamico(self, objeto_excel, texto_linha):
        objeto_excel = str(objeto_excel).strip().upper()
        if not objeto_excel: return False
        
        # 1. Correspondência exata truncada
        truncado = objeto_excel[:45].strip()
        if truncado in texto_linha:
            return truncado
            
        # 2. Quebra do Objeto: "Processo - Natureza - Favorecido"
        if "-" in objeto_excel:
            partes = [p.strip() for p in objeto_excel.split('-')]
            if len(partes) >= 3:
                processo = partes[0]
                natureza = partes[1]
                favorecido = " ".join(partes[2:])
                
                # Exigimos processo e natureza exatos, mas o favorecido usa match dinâmico
                if processo in texto_linha and natureza in texto_linha:
                    nome_encontrado = self.match_dinamico(favorecido, texto_linha)
                    if nome_encontrado:
                        start_idx = texto_linha.find(processo)
                        end_idx = texto_linha.find(nome_encontrado, start_idx) + len(nome_encontrado)
                        objeto_real = texto_linha[start_idx:end_idx].strip()
                        return objeto_real
                        
        return False

    def fill_form(self, row):
        # Garante que a tela sempre esteja travada no inicio do laco automatico
        self.lock_clicks()

        # Garante que carregamos os registros existentes ao menos uma vez por sessão
        if not hasattr(self, 'existing_rows'):
            self.load_existing_records()

        # VALIDADOR WEB: Exclusivo pelo Objeto para Empenhos (com match dinâmico de nome)
        objeto_excel = str(row.get('Objeto', '')).strip().upper()

        for linha_site in self.existing_rows:
            if objeto_excel and not self.is_nan(row.get('Objeto')):
                objeto_real = self.match_objeto_dinamico(objeto_excel, linha_site)
                if objeto_real:
                    self.log(f"Validador Web: Correspondência dinâmica encontrada: '{objeto_real}'. Pulando e atualizando planilha.")
                    return True, f"SKIPPED_DYNAMIC|{objeto_real}"

        self.log(f"Preenchendo registro para {row.get('Favorecido', '')}...")
        
        # Clicar no botão Novo Registro / Novo Empenho e garantir que o form abre
        form_aberto = False
        for tentativa in range(3):
            try:
                # Tenta localizar a imagem do botão de mais verde
                btn_novo = self.page.locator('img[src*="btn_add"]').first
                if btn_novo.is_visible(timeout=2000):
                    btn_novo.click(force=True)
                else:
                    # Alternativa buscando pelo texto ou alt
                    self.page.locator('text="Novo Empenho", img[alt*="Novo"]').first.click(force=True)
            except Exception as e:
                pass
                
            self.page.wait_for_timeout(2000) # Aguarda 2s a animação ou AJAX
            
            # Verifica se o campo alvo realmente apareceu na tela
            if self.page.locator('[name="emp_prog"]').is_visible():
                form_aberto = True
                break
            else:
                self.log("O formulário não abriu após o clique. Tentando novamente...")
                
        if not form_aberto:
            return False, "Não foi possível abrir o formulário de Novo Empenho (botão não funcionou ou form não carregou)."

        # Como temos os names exatos do HTML enviado pelo usuário, vamos usá-los!
        # Adicionei timeout=3000 (3s) para ele não ficar esperando 30s se der erro
        def safe_fill(name, value):
            if not self.is_nan(value):
                try:
                    self.page.locator(f'[name="{name}"]').fill(str(value), timeout=3000)
                except Exception as e:
                    self.log(f"Aviso: erro ao preencher {name}: {e}")

        def safe_select(name, value):
            if not self.is_nan(value):
                try:
                    select_loc = self.page.locator(f'select[name="{name}"]')
                    options = select_loc.locator('option').all()
                    val_str = str(value).lower().strip()
                    
                    # Tentativa 1: Fazer match do primeiro termo da string com o value do <option>
                    # Isso resolve o caso do "3390.46 - Ajuda..." onde a string do Excel tem erro de acentuação
                    primeiro_termo = val_str.split()[0]
                    for opt in options:
                        opt_value = opt.get_attribute('value')
                        if opt_value and primeiro_termo == str(opt_value).lower():
                            select_loc.select_option(value=opt_value, timeout=3000)
                            return
                            
                    # Tentativa 2: Busca por texto contido
                    for opt in options:
                        if val_str in opt.inner_text().lower():
                            opt_value = opt.get_attribute('value')
                            if opt_value:
                                select_loc.select_option(value=opt_value, timeout=3000)
                            return
                            
                    self.log(f"Aviso: O item '{value}' não foi encontrado na lista de '{name}'.")
                except Exception as e:
                    self.log(f"Aviso: erro ao selecionar {name}: {e}")

        # Mapeamento usando os names exatos do código fonte da página
        safe_fill("emp_prog", row.get('Funcional Programática', row.get('Funcional Program\u00e1tica')))
        safe_fill("emp_fonte", row.get('Fonte'))
        safe_select("natureza", row.get('Natureza de Despesa'))
        safe_fill("emp_numero", row.get('Nº do Empenho', row.get('N\u00ba do Empenho')))
        
        data_emp = row.get('Data de Empenho')
        if not self.is_nan(data_emp):
            safe_fill("emp_data", self.format_date(data_emp))

        safe_fill("emp_valor", self.format_money(row.get('Valor')))
        safe_fill("emp_favorecido", row.get('Favorecido'))
        safe_fill("emp_favorecido_cnpj", self.format_document(row.get('CNPJ/CPF')))
        safe_fill("emp_nr_processo", row.get('Nº Processo de Pagamento', row.get('N\u00ba Processo de Pagamento')))
        
        objeto = row.get('Objeto')
        if not self.is_nan(objeto):
            try:
                self.page.locator('textarea[name="emp_objeto"]').fill(str(objeto))
            except:
                pass
                
        safe_select("lic_id", row.get('Nº Processo da Licitação', row.get('N\u00ba Processo da Licita\u00e7\u00e3o')))
        safe_select("cre_id", row.get('Meta do Plano de Trabalho'))
        
        safe_fill("emp_vl_concedente", self.format_money(row.get('Recurso da Concedente', row.get('Recurso do Concedente'))))
        safe_fill("emp_vl_aplicacao", self.format_money(row.get('Recurso de Aplicação Financeira', row.get('Recurso de Aplica\u00e7\u00e3o Financeira'))))
        safe_fill("emp_vl_contrapartida", self.format_money(row.get('Recurso da Contrapartida')))

        # PAUSA DE TESTE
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

        # Clicar em Inserir (O botão na imagem HTML tem name="Inserir"        # Inserir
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
            
            # Clicar em Limpar o formulário já que deu erro e precisamos prosseguir
            try:
                self.page.locator('input[type="reset"], input[value="Limpa"], button:has-text("Limpa")').first.click()
                self.page.wait_for_timeout(1000)
            except:
                pass
                
            return False, msg
            
        # Se não deu erro de pop-up, assume sucesso e aguarda carregar (se o sistema recarregar)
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
