# Desenvolvimento de automação Python para exportação de check-ins do EVO

Quero que você desenvolva uma automação profissional em Python para uma academia que utiliza o sistema EVO.

O objetivo é automatizar a exportação dos check-ins realizados por alunos dos agregadores Wellhub (antigo Gympass) e TotalPass, eliminando a necessidade de acessar manualmente o sistema e exportar os relatórios.

## 1. Contexto do processo manual

Atualmente, o procedimento é:

1. Acessar o site do EVO pelo navegador.
2. No menu lateral esquerdo, acessar:
   **Gerencial → Agregadores → Check-in**
3. Na tela de Check-in, selecionar a data da atividade atual.
4. Manter os agregadores desejados selecionados:
   - Wellhub
   - TotalPass
5. Clicar em Exportar.
6. Confirmar a exportação.
7. Salvar o arquivo gerado.

O EVO possui uma tela específica para esse relatório. O vídeo anexado mostra o procedimento real e deve ser utilizado como referência visual para compreender a interface, os filtros, os botões e o processo de exportação.

Não invente URLs, seletores, nomes de campos ou comportamentos que não tenham sido verificados.

## 2. Tecnologias desejadas

Utilize preferencialmente:

- Python 3
- Playwright para automação do navegador
- Chromium
- openpyxl ou pandas, caso seja necessário manipular os arquivos exportados
- Logging para registrar eventos e erros
- Agendador de Tarefas do Windows para execução automática

Priorize uma solução simples, confiável, organizada e fácil de manter.

Não utilize inteligência artificial, serviços pagos ou APIs externas desnecessárias.

## 3. Horário de funcionamento

A automação deverá funcionar diariamente:

- Início: 06h05
- Intervalo: a cada 10 minutos
- Encerramento: 21h00

A primeira execução deve ocorrer às 06h05.

As execuções seguintes devem ocorrer nos intervalos de 10 minutos, até a última execução às 20h55.

Não executar após as 21h00.

O script deve ser compatível com o Agendador de Tarefas do Windows.

## 4. Navegador persistente

Este é um requisito muito importante.

Quero que a automação utilize um único navegador Chromium e uma única aba do EVO durante todo o expediente.

Não quero que cada execução abra um navegador novo ou crie uma nova aba.

O comportamento esperado é:

1. Abrir o navegador na inicialização da automação.
2. Acessar o EVO.
3. Realizar o login, caso necessário.
4. Manter a sessão autenticada.
5. Reutilizar a mesma página durante todas as execuções.
6. Atualizar a tela ou navegar novamente até o relatório quando necessário.
7. Exportar os dados.
8. Permanecer com o navegador aberto em segundo plano para a próxima execução.

Preferencialmente, utilize Playwright em modo headless, para que a recepção possa continuar utilizando o computador normalmente.

Utilize uma sessão persistente do navegador, se necessário, para manter cookies e autenticação.

Não armazene senhas diretamente no código-fonte.

Se o login exigir interação humana, implemente uma inicialização assistida para que o usuário autentique uma vez e a sessão seja reutilizada.

## 5. Exportação dos check-ins

A cada execução:

1. Verificar a data atual.
2. Acessar a tela de Check-in do EVO.
3. Filtrar a data atual.
4. Selecionar Wellhub e TotalPass, conforme necessário.
5. Exportar os resultados.
6. Confirmar a exportação, caso exista uma janela de confirmação.
7. Salvar o arquivo exportado na pasta configurada.

O script deve respeitar o fluxo real da interface do EVO.

Não tente automatizar a liberação de catracas ou aprovar check-ins. O escopo é exclusivamente consultar e exportar os registros.

## 6. Gerenciamento dos arquivos

A pasta de destino deverá ser configurável.

Exemplo:

C:\Academia\Checkins\

Quero que os arquivos do dia sejam gerados e reutilizados durante o expediente.

Exemplo de estrutura:

C:\Academia\Checkins
    checkins.xlsx
    checkins.csv
    automation.log

Não quero que sejam criadas dezenas de planilhas diferentes a cada execução.

Sempre que possível, mantenha um único arquivo diário atualizado.

Caso o EVO exporte um arquivo temporário, utilize uma pasta temporária e depois mova ou processe o arquivo para o destino definitivo.

Não sobrescreva arquivos antes de verificar se a exportação terminou corretamente.

## 7. Limpeza automática diária

Na primeira execução de um novo dia, o script deverá:

1. Detectar que a data atual é diferente da data da última execução.
2. Excluir os arquivos de exportação do dia anterior.
3. Limpar os dados temporários.
4. Atualizar o registro da data atual.
5. Iniciar uma nova coleta de check-ins.

A limpeza deve afetar exclusivamente os arquivos gerenciados pela automação.

Nunca exclua arquivos fora da pasta configurada.

Implemente verificações de segurança antes de excluir qualquer arquivo.

## 8. Controle de execuções

A automação não deve executar duas exportações simultaneamente.

Se uma execução ainda estiver em andamento quando chegar o próximo horário:

- Não iniciar uma segunda execução.
- Registrar o ocorrido no log.
- Evitar duplicação de arquivos ou conflitos.

Implemente um mecanismo de lock ou controle equivalente.

## 9. Logs e recuperação de erros

Crie um sistema de logs que registre:

- Data e horário de cada execução.
- Início e término da exportação.
- Quantidade de registros exportados, se disponível.
- Caminho do arquivo gerado.
- Erros de navegação.
- Falhas de autenticação.
- Falhas no download.
- Falhas de conexão.
- Limpeza diária realizada.
- Execuções ignoradas por estarem em andamento.

A automação deve tentar se recuperar de falhas temporárias.

Se o EVO estiver indisponível, registrar o erro e tentar novamente na próxima execução programada.

Não interromper definitivamente a automação por uma falha isolada.

## 10. Organização do projeto

Crie uma estrutura organizada semelhante a:

evo-automation/
    main.py
    config.json
    requirements.txt
    README.md
    .gitignore

    src/
        browser.py
        evo.py
        exporter.py
        scheduler.py
        file_manager.py
        logger.py

    exports/
    logs/

A estrutura pode ser ajustada caso exista uma alternativa mais simples e adequada.

## 11. Configuração

Permita configurar:

- URL do EVO.
- Caminho da pasta de exportação.
- Caminho da pasta temporária.
- Intervalo entre execuções.
- Horário de início.
- Horário de encerramento.
- Agregadores desejados.
- Modo headless.

Não deixe essas configurações espalhadas pelo código.

## 12. Qualidade e segurança

O código deve:

- Ser modular e organizado.
- Utilizar funções com responsabilidades claras.
- Ter tratamento de exceções.
- Evitar duplicação de código.
- Utilizar nomes de variáveis claros.
- Não armazenar senhas em arquivos versionados.
- Não excluir arquivos fora do diretório autorizado.
- Não criar novas abas ou navegadores a cada execução.
- Não utilizar APIs privadas ou endpoints não autorizados sem verificar sua legitimidade e permissões.

Se o EVO possuir uma API oficial adequada para esse relatório, avalie se ela é mais confiável do que a automação de interface. Entretanto, não substitua a solução Playwright sem explicar as vantagens e limitações.

## 13. Como quero que você trabalhe

Antes de desenvolver:

1. Analise o vídeo anexado.
2. Identifique o fluxo real de exportação.
3. Explique quais informações ainda precisam ser descobertas.
4. Proponha a arquitetura final.

Depois, desenvolva o projeto completo.

Não me entregue apenas pseudocódigo ou exemplos isolados.

Quero os arquivos completos, prontos para serem executados, com instruções de instalação e configuração no Windows.

Caso algum elemento do EVO não possa ser identificado pelo vídeo, explique exatamente o que preciso inspecionar no navegador, utilizando o DevTools, para obter os seletores ou informações necessárias.

Não invente credenciais, URLs ou seletores.

Ao final, forneça um passo a passo para:

- Instalar as dependências.
- Configurar o EVO.
- Realizar a primeira autenticação.
- Executar a automação manualmente.
- Configurar o Agendador de Tarefas do Windows.
- Testar a limpeza diária.
- Verificar os logs.
- Recuperar a automação após uma falha.

O resultado esperado é uma automação confiável que funcione durante o expediente da academia, exportando os check-ins de Wellhub e TotalPass a cada 10 minutos, utilizando sempre o mesmo navegador e a mesma aba, sem interferir no trabalho da recepção.