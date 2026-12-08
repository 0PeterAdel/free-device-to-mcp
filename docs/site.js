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

const promo = document.getElementById('hero-promo');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
function updatePromo() {
  if (reducedMotion.matches) { promo.pause(); promo.parentElement.classList.remove('playing'); return; }
  promo.muted = true;
  const attempt = promo.play();
  if (attempt) attempt.catch(() => promo.parentElement.classList.remove('playing'));
}
promo.addEventListener('playing', () => { if (!reducedMotion.matches) promo.parentElement.classList.add('playing'); });
promo.addEventListener('error', () => promo.parentElement.classList.remove('playing'));
reducedMotion.addEventListener('change', updatePromo);
updatePromo();

// The walkthrough plays only when at least a quarter of it is on screen.
// Do not set native autoplay: the observer owns playback from the first visit.
const installVideo = document.getElementById('install-video');
let installVisible = false;
function updateInstallVideo() {
  installVideo.muted = true;
  if (!installVisible || reducedMotion.matches || document.hidden) {
    installVideo.pause();
    return;
  }
  const attempt = installVideo.play();
  if (attempt) attempt.catch(() => {});
}
const installObserver = new IntersectionObserver(entries => {
  for (const entry of entries) {
    if (entry.target === installVideo) {
      installVisible = entry.isIntersecting && entry.intersectionRatio >= 0.25;
      updateInstallVideo();
    }
  }
}, {threshold: [0, 0.25]});
installObserver.observe(installVideo);
document.addEventListener('visibilitychange', updateInstallVideo);
reducedMotion.addEventListener('change', updateInstallVideo);
updateInstallVideo();

// Published, versioned release assets. The x64 link also works without JavaScript.
const windowsArch = document.getElementById('windows-arch');
const windowsDownload = document.getElementById('windows-download');
const releaseBase = 'https://github.com/0PeterAdel/free-device-to-mcp/releases/download/v0.3.5-preview.1/';
const rids = ['win-x64','win-x86','win-arm64'];
function selectWindowsDownload() {
  const rid = rids.includes(windowsArch.value) ? windowsArch.value : 'win-x64';
  windowsDownload.href = releaseBase+'FreeMCP-Setup-'+rid+'.exe';
}
windowsArch.addEventListener('change', selectWindowsDownload);
selectWindowsDownload();

// Progressive enhancement: keep the native picker and direct links if JS is unavailable.
const archPicker = document.getElementById('arch-picker');
const archTrigger = document.getElementById('arch-trigger');
const archOptions = document.getElementById('arch-options');
const archCurrent = document.getElementById('arch-current');
const archItems = [...archOptions.querySelectorAll('[role="option"]')];
function selectedIndex() {
  return Math.max(0, archItems.findIndex(item => item.dataset.rid === windowsArch.value));
}
function closeArchPicker(restoreFocus = false) {
  archOptions.hidden = true;
  archTrigger.setAttribute('aria-expanded', 'false');
  if (restoreFocus) archTrigger.focus();
}
function openArchPicker(index = selectedIndex()) {
  archOptions.hidden = false;
  archTrigger.setAttribute('aria-expanded', 'true');
  archItems[index].focus();
}
function syncArchPicker() {
  const index = selectedIndex();
  archCurrent.textContent = windowsArch.options[index].textContent;
  archItems.forEach((item, i) => item.setAttribute('aria-selected', String(i === index)));
}
function chooseArch(index) {
  windowsArch.value = archItems[index].dataset.rid;
  windowsArch.dispatchEvent(new Event('change'));
  closeArchPicker(true);
}
archTrigger.addEventListener('click', () => {
  if (archOptions.hidden) openArchPicker();
  else closeArchPicker(true);
});
archTrigger.addEventListener('keydown', event => {
  if (['ArrowDown','ArrowUp','Home','End'].includes(event.key)) {
    event.preventDefault();
    openArchPicker(event.key === 'Home' ? 0 : event.key === 'End' ? archItems.length - 1 : selectedIndex());
  }
});
archItems.forEach((item, index) => {
  item.addEventListener('click', () => chooseArch(index));
  item.addEventListener('keydown', event => {
    const last = archItems.length - 1;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === 'Home' || event.key === 'End') {
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? last :
        (index + (event.key === 'ArrowDown' ? 1 : -1) + archItems.length) % archItems.length;
      archItems[next].focus();
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      chooseArch(index);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      closeArchPicker(true);
    } else if (event.key === 'Tab') {
      // Return focus to the trigger so the browser tabs to the next real control.
      closeArchPicker(true);
    }
  });
});
document.addEventListener('pointerdown', event => {
  if (!archPicker.contains(event.target)) closeArchPicker();
});
archPicker.addEventListener('focusout', event => {
  if (event.relatedTarget && !archPicker.contains(event.relatedTarget)) closeArchPicker();
});
windowsArch.addEventListener('change', syncArchPicker);
syncArchPicker();
windowsArch.hidden = true;
archPicker.hidden = false;
