import express from 'express';
import cors from 'cors';
import { createServer as createViteServer } from 'vite';
import path from 'path';
import fs from 'fs';
import { initDb } from './server/db.js';
import { apiRouter } from './server/api.js';

async function startServer() {
  const app = express();
  const PORT = 3000;

  // Initialize SQLite Database
  await initDb();

  app.use(cors());
  app.use(express.json());

  // API Routes
  app.use('/api', apiRouter);

  // Catch-all for API routes to prevent Vite from serving index.html
  app.use('/api/*', (req, res) => {
    res.status(404).json({ error: 'API route not found' });
  });

  // Vite middleware for development
  if (process.env.NODE_ENV !== 'production') {
    const hmrPort = Math.floor(Math.random() * 10000) + 30000;
    const vite = await createViteServer({
      server: { 
        middlewareMode: true,
        hmr: { port: hmrPort }
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
    
    // Explicitly serve index.html for all other routes
    app.use('*', async (req, res, next) => {
      try {
        const url = req.originalUrl;
        let template = fs.readFileSync(path.resolve(process.cwd(), 'index.html'), 'utf-8');
        template = await vite.transformIndexHtml(url, template);
        res.status(200).set({ 'Content-Type': 'text/html' }).end(template);
      } catch (e) {
        vite.ssrFixStacktrace(e as Error);
        console.error('Vite HTML Transform Error:', e);
        res.status(500).send(`<div style="background:#171717;color:red;padding:20px;font-family:sans-serif;"><h1>Server Error</h1><pre>${(e as Error).stack}</pre></div>`);
      }
    });
  } else {
    const distPath = path.join(process.cwd(), 'dist');
    app.use(express.static(distPath));
    app.get('*', (req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  const defaultPort = parseInt(process.env.PORT || '3000', 10);
  
  const startListening = (port: number, host: string) => {
    const server = app.listen(port, host, () => {
      const address = server.address();
      const actualPort = typeof address === 'string' ? address : address?.port;
      console.log(`Server running on http://localhost:${actualPort}`);
    }).on('error', (err: any) => {
      if (err.code === 'EADDRINUSE' && port === defaultPort) {
        console.log(`Port ${defaultPort} is in use, trying a random port...`);
        startListening(0, '127.0.0.1');
      } else {
        console.error('Failed to start server:', err);
      }
    });
  };

  startListening(defaultPort, '0.0.0.0');
}

startServer();
