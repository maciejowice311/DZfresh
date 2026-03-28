import { initDb } from './server/db.js';

async function test() {
  try {
    await initDb();
    console.log('DB OK');
  } catch (e) {
    console.error('DB ERROR:', e);
  }
}

test();
