import os
import pandas as pd
from dotenv import load_dotenv
from data_reader import load_data, log_error_in_excel
from EmpenhoSigcon_bot import EmpenhoSigcon_bot
from LiquidacaoSigcon_bot import LiquidacaoSigcon_bot

def main():
    print("Iniciando Robô SIGCON...")
    load_dotenv()
    
    excel_path = os.getenv("EXCEL_PATH")
    user = os.getenv("SIGCON_USER")
    password = os.getenv("SIGCON_PASS")
    
    if not excel_path or not os.path.exists(excel_path):
        print(f"Erro: Arquivo Excel não encontrado no caminho: {excel_path}")
        return

    df = load_data(excel_path)
    if df.empty:
        print("Planilha vazia ou com erro de leitura.")
        return
        
    print(f"Planilha carregada. Foram encontradas {len(df)} linhas para processar.")
    
    bot = EmpenhoSigcon_bot(excel_path, user, password)
    
    try:
        bot.start()
        bot.login()
        
        sucesso_qtd = 0
        erro_qtd = 0
        
        for index, row in df.iterrows():
            try:
                sucesso, msg = bot.fill_form(row)
                
                if msg == "STOP_BOT":
                    print("Execução interrompida pelo comando STOP. Finalizando robô...")
                    break
                    
                if sucesso:
                    print(f"Lançamento da linha {index + 2} concluído com sucesso.")
                    sucesso_qtd += 1
                else:
                    print(f"Erro reportado pelo sistema na linha {index + 2}: {msg}")
                    log_error_in_excel(excel_path, index, msg)
                    erro_qtd += 1
            except Exception as e:
                print(f"Erro crítico ao processar linha {index + 2}: {e}")
                log_error_in_excel(excel_path, index, str(e))
                erro_qtd += 1
                
                # Para evitar que o bot fique preso em uma tela de erro do site,
                # vamos forçar um recarregamento da página alvo para garantir um estado limpo
                print("Recarregando página alvo para próximo registro...")
                try:
                    bot.page.goto(bot.target_url)
                    bot.page.wait_for_load_state("networkidle")
                except:
                    pass

        print("================================")
        print("PROCESSAMENTO FINALIZADO")
        print(f"Sucessos: {sucesso_qtd}")
        print(f"Erros: {erro_qtd}")
        print("================================")

    except Exception as e:
        print(f"Erro crítico durante a execução do robô: {e}")
        print(f"\n[EMPENHO] Processamento finalizado! Sucessos: {sucesso_qtd}, Erros: {erro_qtd}")
    finally:
        bot.close()
        
    # Pergunta para continuar
    resposta = input("\nContinuar para Liquidação? (S/N): ").strip().lower()
    if resposta in ['s', 'sim', 'y', 'yes']:
        print("Iniciando fase de Liquidação...")
        liq_bot = LiquidacaoSigcon_bot(excel_path, user, password)
        try:
            liq_bot.start()
            liq_bot.login()
            
            sucesso_liq = 0
            erro_liq = 0
            
            for index, row in df.iterrows():
                try:
                    sucesso, msg = liq_bot.fill_form(row)
                    
                    if msg == "STOP_BOT":
                        print("Execução de liquidação interrompida pelo comando STOP. Finalizando...")
                        break
                        
                    if sucesso:
                        print(f"Liquidação da linha {index + 2} concluída com sucesso.")
                        sucesso_liq += 1
                    else:
                        print(f"Erro na liquidação da linha {index + 2}: {msg}")
                        log_error_in_excel(excel_path, index, f"Liq: {msg}")
                        erro_liq += 1
                except Exception as e:
                    print(f"Erro crítico na liquidação da linha {index + 2}: {e}")
                    log_error_in_excel(excel_path, index, f"Liq Erro: {e}")
                    erro_liq += 1
                    
                    print("Recarregando página alvo para próximo registro...")
                    try:
                        liq_bot.page.goto(liq_bot.target_url)
                        liq_bot.page.wait_for_load_state("networkidle")
                    except:
                        pass
            
            print(f"\n[LIQUIDAÇÃO] Processamento finalizado! Sucessos: {sucesso_liq}, Erros: {erro_liq}")
        finally:
            liq_bot.close()
    else:
        print("Fase de Liquidação ignorada. Robô finalizado com sucesso!")

if __name__ == "__main__":
    main()
