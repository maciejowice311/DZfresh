import fs from 'fs';
import path from 'path';

const dbPath = path.join(process.cwd(), 'database.json');

let dbData = {
  profiles: [],
  settings: [
    { key: 'apiBaseUrl', value: 'http://local.adspower.net:50325' },
    { key: 'minFollows', value: '180' },
    { key: 'maxFollows', value: '220' },
    { key: 'minWaitMinutes', value: '5' },
    { key: 'maxWaitMinutes', value: '10' }
  ],
  logs: []
};

export async function initDb() {
  if (fs.existsSync(dbPath)) {
    try {
      const data = fs.readFileSync(dbPath, 'utf-8');
      dbData = JSON.parse(data);
    } catch (e) {
      console.error('Failed to parse database.json, using default data.', e);
      saveDb();
    }
  } else {
    saveDb();
  }
  console.log('JSON Database initialized.');
}

function saveDb() {
  fs.writeFileSync(dbPath, JSON.stringify(dbData, null, 2), 'utf-8');
}

export function getDb() {
  return {
    all: async (query: string) => {
      // Very basic mock for the specific queries used in api.ts and bot.ts
      if (query.includes('FROM profiles')) {
        if (query.includes('isActive = 1')) {
          return dbData.profiles.filter(p => p.isActive && p.status !== 'OFF' && p.status !== 'WARMUP - done').sort(() => Math.random() - 0.5).slice(0, 1);
        }
        return [...dbData.profiles].sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime());
      }
      if (query.includes('FROM settings')) return dbData.settings;
      if (query.includes('FROM logs')) return [...dbData.logs].sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()).slice(0, 100);
      return [];
    },
    run: async (query: string, params: any[] = []) => {
      if (query.includes('INSERT INTO profiles')) {
        dbData.profiles.push({
          id: params[0],
          name: params[1],
          status: 'NEW',
          isActive: 1,
          warmupSessions: 0,
          funnelFile: 'funell1.txt',
          createdAt: new Date().toISOString(),
          warmupDoneAt: null
        });
      } else if (query.includes('UPDATE profiles')) {
        const id = params[params.length - 1];
        const profile = dbData.profiles.find(p => p.id === id);
        if (profile) {
          if (query.includes('status = ?')) profile.status = params[query.indexOf('status = ?') > -1 ? params.findIndex((_, i) => query.split('?')[i].includes('status =')) : -1] ?? profile.status; // simplified
          
          // Better parsing for UPDATE
          const updates = query.substring(query.indexOf('SET ') + 4, query.indexOf(' WHERE')).split(',').map(s => s.trim().split(' = ')[0]);
          updates.forEach((field, i) => {
            if (field === 'isActive') profile.isActive = params[i];
            if (field === 'status') profile.status = params[i];
            if (field === 'funnelFile') profile.funnelFile = params[i];
            if (field === 'warmupSessions') profile.warmupSessions = params[i];
            if (field === 'name') profile.name = params[i];
            if (field === 'warmupDoneAt') profile.warmupDoneAt = new Date().toISOString();
          });
        }
      } else if (query.includes('DELETE FROM profiles')) {
        dbData.profiles = dbData.profiles.filter(p => p.id !== params[0]);
      } else if (query.includes('DELETE FROM logs')) {
        dbData.logs = [];
      } else if (query.includes('UPDATE settings')) {
        const setting = dbData.settings.find(s => s.key === params[1]);
        if (setting) setting.value = params[0];
        else dbData.settings.push({ key: params[1], value: params[0] });
      } else if (query.includes('INSERT INTO logs')) {
        dbData.logs.push({
          id: Date.now() + Math.random(),
          timestamp: new Date().toISOString(),
          message: params[0]
        });
      }
      saveDb();
    }
  };
}

