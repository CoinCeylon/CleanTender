import { openSession } from './session.js';
const session = await openSession();
try { console.log('Midnight wallet synchronized.'); } finally { await session.close(); }
