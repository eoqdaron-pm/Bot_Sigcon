import os
import json
import fitz  # PyMuPDF
from google import genai
from google.genai import types
from openpyxl import load_workbook
import pandas as pd

class ExtratorProcessos_bot:
    def __init__(self, folder_path, excel_path, api_key, logger=None, ui_callback=None):
        self.folder_path = folder_path
        self.excel_path = excel_path
        self.logger = logger
        self.ui_callback = ui_callback
        self.stop_requested = False
        
        # Configure Gemini API
        self.client = genai.Client(api_key=api_key)
        self.target_model = 'gemini-3.1-flash-lite'
        
        try:
            # Lista os modelos disponíveis na conta do usuário
            available_models = [m.name for m in self.client.models.list()]
            self.log(f"Modelos de IA disponíveis para essa chave: {', '.join(available_models[:5])}...")
            
            # Tenta pegar a melhor versão possível (Priorizando 3.1 Flash Lite devido aos altos limites da camada gratuita: 500 RPD e 15 RPM)
            for prefered in ['models/gemini-3.1-flash-lite', 'models/gemini-3.1-flash', 'models/gemini-3.5-flash', 'models/gemini-2.5-flash']:
                if prefered in available_models:
                    self.target_model = prefered.replace('models/', '')
                    break
                    
            self.log(f"Modelo selecionado automaticamente: {self.target_model}")
        except Exception as e:
            self.log(f"Aviso ao buscar modelos: {e}")
            self.target_model = 'gemini-3.1-flash-lite'
        
        self.system_prompt = """Você é um especialista em análise de processos financeiros de prestação de contas.
Sua missão é extrair as informações do documento (PDF/Imagem) para preencher uma planilha, retornando ESTRITAMENTE um objeto JSON.

REGRAS DE EXTRAÇÃO E PADRÕES FIXOS:
- "Funcional programática": Retorne SEMPRE o valor "393".
- "Fonte": Retorne SEMPRE o valor "1500000".
- "Nº do Empenho": Retorne o valor "Rec" QUANDO não identificar um Número de Recibo (NR), Número de Nota Fiscal ou fatura. Se identificar um número, retorne-o.
- "Documento": Retorne SEMPRE o valor "Recibo".
- "Natureza da Despesa": Analise o contexto e classifique ESTRITAMENTE em UMA das seguintes opções:
    - "3390.14 - Diárias"
    - "3390.30 - Material de Consumo"
    - "3390.33 - Passagens"
    - "3390.36 - Serviços de Terceiros (Pessoa Fisica)"
    - "3390.39 - Serviços de Terceiros (Pessoa Juridica)"
    - "3390.46 - Ajuda de custo"
    - "3390.47 - Obrigações tributárias e contributivas"
    - "3390.48 - Outros auxílios Financeiros a pessoa fisica (Bolsa)"
- "Data de Empenho": Data presente no recibo ou nota fiscal (Formato DD/MM/AAAA).
- "Data de Pagamento": Data do comprovante de transação bancária (Formato DD/MM/AAAA).
- "Valor": Valor líquido do comprovante (Apenas números e ponto, ex: 1500.00).
- "Favorecido": Nome do beneficiado.
- "Nº do Documento": Numero do documento do favorecido (CNPJ ou CPF de quem recebeu o pagamento).
- "Objeto": Siga rigorosamente estes modelos baseando-se na rubrica (Natureza da Despesa):
    - Se 3390.14, 3390.36, 3390.48 ou 3390.46: Use o modelo "Numero do processo (capa) - Natureza da despesa - Favorecido".
    - Se 3390.47: Use o modelo "Numero do processo (capa) - Natureza da despesa - Numero do empenho (Recibo/NF/Fatura) - Favorecido - Valor".
    - Se 3390.30, 3390.39, 3390.33: Use o modelo "Numero do processo (capa) - Natureza da despesa - Numero do empenho (Recibo/NF/Fatura) - Favorecido - Valor".
- "Recurso da concedente": Deve ser exatamente igual ao "Valor".

REGRA ESPECIAL PARA MÚLTIPLOS COMPROVANTES:
Caso detecte mais de um comprovante no nome da mesma pessoa no documento, verifique se é um estorno por dados inválidos e, neste caso, considere APENAS o recibo/comprovante válido mais recente. Se forem dois pagamentos distintos válidos, registre ambos separadamente na planilha (gere um objeto para cada).

FORMATO DE SAÍDA:
Retorne APENAS um ARRAY JSON (uma lista `[...]`) contendo um ou mais objetos com as chaves descritas acima (sem formatação markdown ```json). Extraia rigorosamente TODOS os pagamentos e crie um objeto para cada um deles na lista."""

    def log(self, msg):
        if self.logger:
            self.logger(str(msg))
        else:
            print(str(msg))

    def extract_text_from_pdf(self, pdf_path):
        text = ""
        try:
            with fitz.open(pdf_path) as doc:
                for page in doc:
                    text += page.get_text() + "\n"
        except Exception as e:
            self.log(f"Erro ao ler PDF {os.path.basename(pdf_path)}: {e}")
        return text

    def analyze_document_with_ai(self, file_reference, filename, retries=20):
        import time
        num_processo = filename.replace('.pdf', '')
        prompt = f"O Número deste Processo (Capa) é: {num_processo}\n\n{self.system_prompt}\n\nAnalise detalhadamente o arquivo PDF fornecido e extraia TODOS os pagamentos distintos."
        
        for attempt in range(retries):
            try:
                response = self.client.models.generate_content(
                    model=self.target_model,
                    contents=[file_reference, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )
                resp_text = response.text.strip()
                
                # Limpa marcações markdown
                if resp_text.startswith("```json"):
                    resp_text = resp_text[7:]
                if resp_text.startswith("```"):
                    resp_text = resp_text[3:]
                if resp_text.endswith("```"):
                    resp_text = resp_text[:-3]
                    
                resp_text = resp_text.strip()
                
                data = json.loads(resp_text)
                return data
                
            except Exception as e:
                error_str = str(e)
                if "429" in error_str or "quota" in error_str.lower():
                    self.log(f"Aviso: Limite do Google atingido. O robô ativou a 'Paciência Infinita'. Descansando por 62 segundos... (Tentativa {attempt+1}/{retries})")
                    time.sleep(62)
                else:
                    self.log(f"Erro na IA ao processar arquivo: {e}")
                    try:
                        self.log(f"Resposta bruta que causou erro: {response.text[:200]}...")
                    except:
                        pass
                    return None
        self.log("Falha persistente após várias tentativas.")
        return None

    def append_to_excel(self, data, filename=""):
        try:
            from data_reader import load_data
            df = load_data(self.excel_path)
            
            if isinstance(data, dict):
                data = [data]
            elif not isinstance(data, list):
                self.log(f"Erro: O formato dos dados extraídos é inválido ({type(data)}).")
                return False
                
            num_processo = filename.replace('.pdf', '') if filename else ""

            linhas = []
            for item in data:
                if not isinstance(item, dict): continue
                # Formata o valor monetário com vírgula para a planilha
                try:
                    v_str = str(item.get("Valor", "0")).replace('R$', '').strip()
                    valor_float = float(v_str)
                    valor_formatado = f"{valor_float:.2f}".replace('.', ',')
                except:
                    valor_formatado = str(item.get("Valor", ""))

                # Mapeamento EXATO com as colunas da planilha do usuário
                nova_linha = {
                    "Funcional Programática": item.get("Funcional programática", ""),
                    "Fonte": item.get("Fonte", ""),
                    "Natureza de Despesa": item.get("Natureza da Despesa", ""),
                    "Nº do Empenho": item.get("Nº do Empenho", ""),
                    "Data de Empenho": item.get("Data de Empenho", ""),
                    "Data de Pagamento": item.get("Data de Pagamento", ""),
                    "Valor": valor_formatado,
                    "Favorecido": item.get("Favorecido", ""),
                    "CNPJ/CPF": item.get("Nº do Documento", ""),
                    "Nº Processo de Pagamento": "",
                    "Objeto": item.get("Objeto", ""),
                    "Documento": item.get("Documento", ""),
                    "Recurso da Concedente": valor_formatado
                }
                linhas.append(nova_linha)
                
            if not linhas:
                return False
            
            # Converte as novas linhas para DataFrame e concatena
            df_novas = pd.DataFrame(linhas)
            if df.empty:
                df = df_novas
            else:
                df = pd.concat([df, df_novas], ignore_index=True)
                
            df.to_excel(self.excel_path, index=False)
            return True
        except Exception as e:
            self.log(f"Erro ao salvar na planilha: {e}")
            return False

    def start_extraction(self):
        self.log(f"--- INICIANDO EXTRAÇÃO DE PROCESSOS (IA) ---")
        if not os.path.exists(self.folder_path):
            self.log(f"Erro: Pasta '{self.folder_path}' não encontrada.")
            return

        pdf_files = [f for f in os.listdir(self.folder_path) if f.lower().endswith('.pdf')]
        
        if len(pdf_files) == 0:
            self.log("Nenhum arquivo PDF encontrado na pasta selecionada.")
            return
            
        self.log(f"Encontrados {len(pdf_files)} arquivos PDF na pasta.")
        
        sucessos = 0
        erros = 0
        
        for idx, filename in enumerate(pdf_files):
            if self.stop_requested:
                self.log("\n[!] Loop de extração interrompido pelo usuário. A planilha já está salva com os dados coletados até o momento.")
                break
                
            file_path = os.path.join(self.folder_path, filename)
            self.log(f"\n[{idx+1}/{len(pdf_files)}] Processando {filename}...")
            
            try:
                self.log(f"Fazendo upload temporário do PDF para a API do Gemini...")
                uploaded_file = self.client.files.upload(file=file_path)
                
                self.log(f"Enviando dados multimodais para o Google Gemini...")
                data = self.analyze_document_with_ai(uploaded_file, filename)
                
                if data:
                    items = data if isinstance(data, list) else [data]
                    for item in items:
                        if isinstance(item, dict):
                            self.log(f"Sucesso: Favorecido identificado: {item.get('Favorecido')} | Valor: {item.get('Valor')}")
                            
                    if self.append_to_excel(data, filename):
                        self.log(f"Dados inseridos na planilha Origem com sucesso ({len(items)} registros).")
                        sucessos += 1
                    else:
                        erros += 1
                else:
                    self.log(f"Falha na IA ao estruturar os dados do arquivo {filename}.")
                    erros += 1
                    
                self.log(f"Removendo arquivo dos servidores do Google...")
                self.client.files.delete(name=uploaded_file.name)
            except Exception as e:
                self.log(f"Erro no fluxo de upload/análise do Gemini para {filename}: {e}")
                erros += 1
                
        self.log(f"\n[EXTRAÇÃO CONCLUÍDA] Arquivos Lidos: {sucessos} | Erros: {erros}")
