const fs = require('fs');
const html = fs.readFileSync('debug.html', 'utf8');
const match = html.match(/id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)<\/script>/);
if (match) {
  const data = JSON.parse(match[1]);
  fs.writeFileSync('rehydration.json', JSON.stringify(data, null, 2));
  console.log('Saved rehydration.json');
} else {
  console.log('No match');
}
