import { getDb } from './db.js';
import { spawn, exec } from 'child_process';
import path from 'path';

let isRunning = false;
let isPaused = false;
let currentProfileId: string | null = null;
let currentAction: string | null = null;
let dependenciesInstalled = false;

export function getBotState() {
  return { isRunning, isPaused, currentProfileId, currentAction };
}

async function ensurePythonDependencies(): Promise<boolean> {
  if (dependenciesInstalled) return true;
  log('[INFO] Sprawdzanie i instalowanie zależności Pythona (requests, selenium)...');

  const commands = [
    'python3 -m venv venv && ./venv/bin/pip install requests selenium',
    'python3 -m pip install requests selenium --break-system-packages',
    'python -m pip install requests selenium --break-system-packages',
    'pip3 install requests selenium --break-system-packages',
    'pip install requests selenium --break-system-packages',
    'python3 -m pip install requests selenium',
    'python -m pip install requests selenium',
    'rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/cache/apt/archives/lock && dpkg --configure -a && apt-get update && apt-get install -y python3-pip && python3 -m pip install requests selenium --break-system-packages',
    'rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/cache/apt/archives/lock && dpkg --configure -a && apt-get update && apt-get install -y python3-requests python3-selenium'
  ];

  let lastError = '';
  for (const cmd of commands) {
    try {
      await new Promise<void>((resolve, reject) => {
        exec(cmd, (error, stdout, stderr) => {
          if (error) {
            reject(stderr || error.message);
          } else {
            resolve();
          }
        });
      });
      log(`[INFO] Zależności zainstalowane pomyślnie (${cmd})`);
      dependenciesInstalled = true;
      return true;
    } catch (e: any) {
      lastError = e.toString();
    }
  }

  log(`[ERROR] Nie udało się zainstalować zależności. Ostatni błąd: ${lastError.substring(0, 150)}`);
  return false;
}

export async function startBot() {
  if (isRunning && !isPaused) return;
  isRunning = true;
  isPaused = false;
  log('Bot uruchomiony.');
  const depsOk = await ensurePythonDependencies();
  if (!depsOk) {
    log('[ERROR] Zatrzymuję bota z powodu braku zależności.');
    stopBot();
    return;
  }
  runLoop();
}

export function pauseBot() {
  if (!isRunning) return;
  isPaused = true;
  log('Bot wstrzymany (dokończy obecną akcję).');
}

export function stopBot() {
  isRunning = false;
  isPaused = false;
  currentProfileId = null;
  currentAction = null;
  log('Bot zatrzymany całkowicie.');
}

async function log(message: string) {
  const db = getDb();
  await db.run('INSERT INTO logs (message) VALUES (?)', [message]);
  console.log(`[BOT] ${message}`);
}

function sleep(ms: number) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

function getRandomInt(min: number, max: number) {
  return Math.floor(Math.random() * (max - min + 1)) + min;
}

async function getSettings() {
  const db = getDb();
  const rows = await db.all('SELECT * FROM settings');
  return rows.reduce((acc, curr) => ({ ...acc, [curr.key]: curr.value }), {});
}

async function runPythonScript(scriptName: string, args: string[]): Promise<void> {
  const scriptPath = path.join(process.cwd(), 'bot_scripts', scriptName);
  
  const trySpawn = (command: string): Promise<void> => {
    return new Promise((resolve, reject) => {
      try {
        const proc = spawn(command, [scriptPath, ...args.map(a => String(a || ''))]);
        let errorEmitted = false;

        proc.on('error', (err: any) => {
          errorEmitted = true;
          reject(err);
        });

        proc.stdout?.on('data', (data) => {
          const msg = data.toString().trim();
          if (msg) log(`[${scriptName}] ${msg}`);
        });

        proc.stderr?.on('data', (data) => {
          const msg = data.toString().trim();
          if (msg) log(`[ERROR ${scriptName}] ${msg}`);
        });

        proc.on('close', (code) => {
          if (errorEmitted) return; // Already rejected in 'error' handler
          if (code === 0) resolve();
          else reject(new Error(`Script ${scriptName} exited with code ${code}`));
        });
      } catch (e) {
        reject(e);
      }
    });
  };

  try {
    await trySpawn('./venv/bin/python');
  } catch (errVenv: any) {
    if (errVenv.code === 'ENOENT' || errVenv.message.includes('ENOENT')) {
      log(`[INFO] './venv/bin/python' not found, trying 'python3'...`);
      try {
        await trySpawn('python3');
      } catch (err: any) {
        if (err.code === 'ENOENT' || err.message.includes('ENOENT')) {
          log(`[INFO] 'python3' not found, trying 'python' instead...`);
          try {
            await trySpawn('python');
          } catch (fallbackErr: any) {
            log(`[ERROR ${scriptName}] Fallback also failed: ${fallbackErr.message}`);
            throw fallbackErr;
          }
        } else {
          log(`[ERROR ${scriptName}] Failed to start Python process: ${err.message}`);
          throw err;
        }
      }
    } else {
      log(`[ERROR ${scriptName}] Failed to start Python process (venv): ${errVenv.message}`);
      throw errVenv;
    }
  }
}

async function runLoop() {
  const db = getDb();

  while (isRunning) {
    if (isPaused) {
      await sleep(2000);
      continue;
    }

    // Get next active profile
    const profiles = await db.all(`
      SELECT * FROM profiles 
      WHERE isActive = 1 AND status != 'OFF' AND status != 'WARMUP - done'
      ORDER BY RANDOM() LIMIT 1
    `);

    if (profiles.length === 0) {
      log('Brak aktywnych profili do przetworzenia. Czekam 10 sekund...');
      await sleep(10000);
      continue;
    }

    const profile = profiles[0];
    currentProfileId = profile.id;
    const settings = await getSettings();

    try {
      log(`Rozpoczynam pracę na profilu: ${profile.name} (Status: ${profile.status})`);

      if (profile.status === 'NEW' || profile.status === 'WARMUP - pending') {
        currentAction = 'WARMUP';
        if (profile.status === 'NEW') {
          await db.run('UPDATE profiles SET status = ? WHERE id = ?', ['WARMUP - pending', profile.id]);
        }

        log(`[${profile.name}] Krok 1/2: Dodawanie posta...`);
        await runPythonScript('DZpost.py', ['--profile-id', profile.id, '--api-url', settings.apiBaseUrl]);

        const follows = getRandomInt(parseInt(settings.minFollows), parseInt(settings.maxFollows));
        log(`[${profile.name}] Krok 2/2: Rozdaję follow (limit: ${follows})...`);
        await runPythonScript('DZfollow.py', ['--profile-id', profile.id, '--max-follows', follows.toString(), '--api-url', settings.apiBaseUrl]);

        const newSessions = profile.warmupSessions + 1;
        if (newSessions >= 4) {
          log(`[${profile.name}] Zakończono 4 sesje WARMUP! Zmieniam status na 'WARMUP - done' i wyłączam profil.`);
          await db.run(`
            UPDATE profiles 
            SET status = 'WARMUP - done', isActive = 0, warmupSessions = ?, warmupDoneAt = CURRENT_TIMESTAMP 
            WHERE id = ?
          `, [newSessions, profile.id]);
        } else {
          log(`[${profile.name}] Zakończono sesję ${newSessions}/4.`);
          await db.run('UPDATE profiles SET warmupSessions = ? WHERE id = ?', [newSessions, profile.id]);
        }

      } else if (profile.status === 'DM - pending') {
        currentAction = 'DM';
        log(`[${profile.name}] Wysyłanie początkowych wiadomości DM...`);
        await runPythonScript('DZdm1.py', ['--profile-id', profile.id, '--api-url', settings.apiBaseUrl]);
        
        log(`[${profile.name}] Zakończono DM. Zmieniam status na READY.`);
        await db.run('UPDATE profiles SET status = ? WHERE id = ?', ['READY', profile.id]);

      } else if (profile.status === 'FUNNEL') {
        currentAction = 'FUNNEL';
        log(`[${profile.name}] Uruchamiam lejek sprzedażowy (plik: ${profile.funnelFile})...`);
        await runPythonScript('DZdm2.py', ['--profile-id', profile.id, '--message-file', profile.funnelFile, '--api-url', settings.apiBaseUrl]);
        log(`[${profile.name}] Lejek zakończony na ten moment.`);
      }

    } catch (error: any) {
      log(`[BŁĄD] Profil ${profile.name}: ${error.message}`);
    }

    currentProfileId = null;
    currentAction = null;

    if (!isRunning || isPaused) continue;

    const waitMins = getRandomInt(parseInt(settings.minWaitMinutes), parseInt(settings.maxWaitMinutes));
    log(`Zakończono pracę na profilu. Czekam losowo ${waitMins} minut przed następnym...`);
    
    // Wait in small chunks to allow stopping/pausing
    const waitMs = waitMins * 60 * 1000;
    const chunks = waitMs / 1000;
    for (let i = 0; i < chunks; i++) {
      if (!isRunning || isPaused) break;
      await sleep(1000);
    }
  }
}
