import express from 'express';
import { getDb } from './db.js';
import { startBot, stopBot, pauseBot, getBotState } from './bot.js';
import fs from 'fs';
import path from 'path';

export const apiRouter = express.Router();

// --- PROFILES ---
apiRouter.get('/profiles', async (req, res) => {
  try {
    const db = getDb();
    const profiles = await db.all('SELECT * FROM profiles ORDER BY createdAt DESC');
    res.json(profiles);
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.post('/profiles', async (req, res) => {
  try {
    const db = getDb();
    const { id, name } = req.body;
    await db.run('INSERT INTO profiles (id, name) VALUES (?, ?)', [id, name]);
    res.json({ success: true });
  } catch (e: any) {
    res.status(400).json({ error: e.message });
  }
});

apiRouter.put('/profiles/:id', async (req, res) => {
  try {
    const db = getDb();
    const { id } = req.params;
    const { name, status, isActive, funnelFile, warmupSessions } = req.body;
    
    const updates = [];
    const values = [];
    
    if (name !== undefined) { updates.push('name = ?'); values.push(name); }
    if (status !== undefined) { updates.push('status = ?'); values.push(status); }
    if (isActive !== undefined) { updates.push('isActive = ?'); values.push(isActive); }
    if (funnelFile !== undefined) { updates.push('funnelFile = ?'); values.push(funnelFile); }
    if (warmupSessions !== undefined) { updates.push('warmupSessions = ?'); values.push(warmupSessions); }
    
    if (updates.length > 0) {
      values.push(id);
      await db.run(`UPDATE profiles SET ${updates.join(', ')} WHERE id = ?`, values);
    }
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.delete('/profiles/:id', async (req, res) => {
  try {
    const db = getDb();
    await db.run('DELETE FROM profiles WHERE id = ?', [req.params.id]);
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

// --- SETTINGS ---
apiRouter.get('/settings', async (req, res) => {
  try {
    const db = getDb();
    const settings = await db.all('SELECT * FROM settings');
    const settingsObj = settings.reduce((acc: any, curr: any) => ({ ...acc, [curr.key]: curr.value }), {});
    res.json(settingsObj);
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.post('/settings', async (req, res) => {
  try {
    const db = getDb();
    const settings = req.body;
    for (const [key, value] of Object.entries(settings)) {
      await db.run('UPDATE settings SET value = ? WHERE key = ?', [String(value), key]);
    }
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

// --- LOGS ---
apiRouter.get('/logs', async (req, res) => {
  try {
    const db = getDb();
    const logs = await db.all('SELECT * FROM logs ORDER BY timestamp DESC LIMIT 100');
    res.json(logs.reverse());
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.delete('/logs', async (req, res) => {
  try {
    const db = getDb();
    await db.run('DELETE FROM logs');
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

// --- BOT CONTROL ---
apiRouter.get('/bot/state', (req, res) => {
  try {
    res.json(getBotState());
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.post('/bot/start', (req, res) => {
  try {
    startBot();
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.post('/bot/pause', (req, res) => {
  try {
    pauseBot();
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

apiRouter.post('/bot/stop', (req, res) => {
  try {
    stopBot();
    res.json({ success: true });
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});

// --- FILES ---
apiRouter.get('/files/funnels', (req, res) => {
  try {
    const funellDir = path.join(process.cwd(), 'funell');
    if (!fs.existsSync(funellDir)) {
      fs.mkdirSync(funellDir, { recursive: true });
    }
    const files = fs.readdirSync(funellDir).filter(f => f.endsWith('.txt'));
    res.json(files);
  } catch (e: any) {
    res.status(500).json({ error: e.message });
  }
});
