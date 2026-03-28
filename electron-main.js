import { app, BrowserWindow } from 'electron';
import path from 'path';
import { fileURLToPath } from 'url';
import { spawn } from 'child_process';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

let mainWindow;
let serverProcess;

let serverUrl = null;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    show: false,
    backgroundColor: '#171717',
    title: 'Datezone Bot Controller',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  mainWindow.webContents.on('console-message', (event, details, ...args) => {
    let msg = details?.message;
    let lvl = details?.level;
    let src = details?.sourceId;
    let ln = details?.line;
    
    // Fallback for older electron versions if details is just the level number
    if (typeof details === 'number') {
      lvl = details;
      msg = args[0];
      ln = args[1];
      src = args[2];
    }

    // Ignore expected dev warnings
    if (msg && (msg.includes('Electron Security Warning') || msg.includes('Download the React DevTools'))) {
      return;
    }

    if (lvl >= 2) { // 2 = warning, 3 = error
      console.error(`[Browser Error] ${msg} (at ${src}:${ln})`);
    } else {
      console.log(`[Browser] ${msg}`);
    }
  });

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  if (serverUrl) {
    mainWindow.loadURL(serverUrl);
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

app.whenReady().then(() => {
  // Start the backend server
  serverProcess = spawn('npx tsx server.ts', {
    cwd: process.cwd(),
    shell: true
  });

  let outputBuffer = '';
  serverProcess.stdout.on('data', (data) => {
    const output = data.toString();
    console.log(`Server: ${output}`);
    
    // Extract the dynamic URL from the server output
    if (!serverUrl) {
      outputBuffer += output;
      const match = outputBuffer.match(/Server running on (http:\/\/localhost:\d+)/);
      if (match) {
        serverUrl = match[1];
        if (mainWindow) {
          mainWindow.loadURL(serverUrl);
        }
      }
    }
  });

  serverProcess.stderr.on('data', (data) => {
    console.error(`Server Error: ${data}`);
  });

  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('quit', () => {
  if (serverProcess) {
    if (process.platform === 'win32' && serverProcess.pid) {
      // Force kill the process tree on Windows to prevent zombie servers
      spawn('taskkill', ['/pid', serverProcess.pid, '/f', '/t']);
    } else {
      serverProcess.kill();
    }
  }
});
