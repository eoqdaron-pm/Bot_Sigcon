import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=api_key)

pdf_path = r"C:\Users\daniel.projetos\Fundação Uniselva\Projetos - Documentos\SETOR - PRESTAÇÃO DE CONTAS\SIGCON\3.011.027\PROCESSOS\origem teste\20250018676.pdf"

print("Fazendo upload do arquivo para a API do Gemini...")
sample_file = genai.upload_file(path=pdf_path)
print(f"Arquivo enviado: {sample_file.uri}")

prompt = """Você é um analista financeiro. Analise este processo PDF e extraia os dados para uma planilha.
Retorne um ÚNICO JSON.
Chaves:
numero_empenho
data_empenho
numero_documento
data_pagamento
favorecido
valor
natureza_despesa
objeto
"""

model = genai.GenerativeModel('gemini-1.5-flash-latest', generation_config={"response_mime_type": "application/json"})
try:
    response = model.generate_content([sample_file, prompt])
    print("Resposta bruta:")
    print(response.text)
    print("Sucesso!")
except Exception as e:
    print(f"Erro: {e}")
finally:
    genai.delete_file(sample_file.name)
