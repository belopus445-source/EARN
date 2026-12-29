/**
 * НейроХудожник — настольное приложение (Windows).
 *
 * Весь рендерер — это статическая сборка Vite (`dist/`), поэтому вместо
 * file:// (где недоступны fetch/XHR к локальным файлам, например датасету
 * «Болтунишки») поднимаем привилегированную схему `app://` и раздаём dist
 * через protocol.handle. Относительные URL (`./datasets/classics.txt`),
 * воркеры, WASM и кэш работают так же, как в вебе.
 */
const { app, BrowserWindow, shell, protocol, session } = require('electron');
const path = require('node:path');
const fs = require('node:fs');

// Схема регистрируется ДО ready — иначе standard/secure не применятся
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'app',
    privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true },
  },
]);

const DIST_DIR = path.join(__dirname, '..', 'dist');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.webmanifest': 'application/manifest+json',
  '.txt': 'text/plain; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.wasm': 'application/wasm',
};

function resolveDistFile(urlPathname) {
  let rel = decodeURIComponent(urlPathname);
  if (rel.endsWith('/')) rel += 'index.html';
  const filePath = path.normalize(path.join(DIST_DIR, rel));
  // Защита от выхода за пределы dist (../..)
  if (!filePath.startsWith(DIST_DIR + path.sep) && filePath !== DIST_DIR) return null;
  if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) return filePath;
  // SPA-откат
  if (!path.extname(rel)) {
    const indexPath = path.join(DIST_DIR, 'index.html');
    if (fs.existsSync(indexPath)) return indexPath;
  }
  return null;
}

function registerAppProtocol() {
  protocol.handle('app', async (request) => {
    try {
      const url = new URL(request.url);
      const filePath = resolveDistFile(url.pathname === '/' ? '/index.html' : url.pathname);
      if (!filePath) return new Response('Not Found', { status: 404 });
      const ext = path.extname(filePath).toLowerCase();
      const headers = {
        'content-type': MIME[ext] ?? 'application/octet-stream',
        'cache-control': ext === '.html' ? 'no-cache' : 'public, max-age=31536000, immutable',
      };
      return new Response(fs.readFileSync(filePath), { status: 200, headers });
    } catch (err) {
      return new Response(`Error: ${err}`, { status: 500 });
    }
  });
}

function uniqueDownloadPath(suggested) {
  const dir = app.getPath('downloads');
  const safe = (suggested || 'neuroartist.png').replace(/[\\/:*?"<>|]/g, '_');
  const ext = path.extname(safe);
  const base = path.basename(safe, ext);
  let candidate = path.join(dir, safe);
  let n = 1;
  while (fs.existsSync(candidate)) {
    candidate = path.join(dir, `${base} (${n})${ext}`);
    n += 1;
  }
  return candidate;
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1320,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    title: 'НейроХудожник',
    backgroundColor: '#0a0812',
    autoHideMenuBar: true,
    show: false,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });

  win.once('ready-to-show', () => win.show());
  win.setMenuBarVisibility(false);

  // Внешние ссылки — в системном браузере, не в окне приложения
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    return { action: 'deny' };
  });

  win.loadURL('app://bundle/index.html');
  return win;
}

app.whenReady().then(() => {
  registerAppProtocol();

  // Кнопку «Скачать PNG» кладём сразу в «Загрузки», не спрашивая куда (удобнее)
  session.defaultSession.on('will-download', (_event, item) => {
    item.setSavePath(uniqueDownloadPath(item.getFilename()));
  });

  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
