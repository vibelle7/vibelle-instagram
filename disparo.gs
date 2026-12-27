/**
 * Chama o robô DESPERTAR no GitHub a cada 5 minutos.
 * Roda no Google Apps Script da Vibelle. A chave do GitHub (só este repositório, só Actions)
 * fica em Configurações do projeto > Propriedades do script > GITHUB_TOKEN, nunca neste arquivo.
 */
function disparar() {
  const chave = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  UrlFetchApp.fetch('https://api.github.com/repos/vibelle7/vibelle-instagram/actions/workflows/despertar.yml/dispatches', {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + chave, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main', inputs: { modo: 'rodar' } })
  });
}

function ligar() {
  desligar();
  ScriptApp.newTrigger('disparar').timeBased().everyMinutes(5).create();
}

function desligar() {
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'disparar')
    .forEach(t => ScriptApp.deleteTrigger(t));
}
