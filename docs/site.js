'use strict';
const button = document.getElementById('copy-command');
const command = document.getElementById('linux-command');
const status = document.getElementById('copy-status');
if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(command.textContent);
      status.textContent = 'Command copied. Paste it into your terminal as your normal user.';
    } catch {
      status.textContent = 'Copy was blocked by your browser. Select and copy the command manually.';
    }
  });
}
