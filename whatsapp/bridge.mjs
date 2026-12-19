// Links Lucie to one WhatsApp account (as a linked device, with the Baileys library).
// Lucie starts this program and talks to it over JSON lines: see luice/channels/whatsapp.py for the messages.
// Standard output carries only those messages. Everything for people goes to standard error.
//
// Settings (environment variables):
//   WHATSAPP_AUTH_DIR        where the login is kept. On Fly this must be on the volume, or every deploy logs out.
//   WHATSAPP_PAIRING_NUMBER  the number to link, digits only with country code (2348012345678). Needed once.
import { createInterface } from 'node:readline';
import { Buffer } from 'node:buffer';
import { chmodSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import makeWASocket, {
  Browsers,
  DisconnectReason,
  downloadMediaMessage,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';

const AUTH_DIR = process.env.WHATSAPP_AUTH_DIR || './auth';
const PAIRING_NUMBER = (process.env.WHATSAPP_PAIRING_NUMBER || '').replace(/\D/g, '');
const MAX_FILE = 10 * 1024 * 1024; // the same limit as Telegram
const SEND_GAP_MS = 1200; // a pause between messages, so the account does not look like a spam machine
const BACKOFF_FIRST_MS = 1000;
const BACKOFF_MAX_MS = 60000;
const FILE_TYPES = /pdf|word|officedocument|text\/plain/i;

// The pairing code is also kept in a private file, for when the log cannot be read. It lasts about a minute and is
// removed as soon as the account is linked.
const CODE_FILE = join(AUTH_DIR, 'pairing-code.txt');
function keepCode(code) {
  try {
    mkdirSync(AUTH_DIR, { recursive: true });
    writeFileSync(CODE_FILE, `${code}\n`, { mode: 0o600 });
  } catch {
    // the log still has it
  }
}
function dropCode() {
  rmSync(CODE_FILE, { force: true });
}

const logger = pino({ level: 'warn' }, pino.destination(2));
const note = (text) => process.stderr.write(`${text}\n`);
const emit = (obj) => process.stdout.write(`${JSON.stringify(obj)}\n`);

let sock = null;
let open = false;
let stopping = false;
let backoff = BACKOFF_FIRST_MS;
let pairingAsked = false;
const known = new Set(); // chats that wrote to us or that WhatsApp confirmed, so we skip the lookup for them

// ---- sending: one at a time, with a gap -----------------------------------------------------------------------
let queue = Promise.resolve();
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function deliver({ id, chat, text }) {
  try {
    if (!open || !sock) throw new Error('not connected');
    if (!known.has(chat) && chat.endsWith('@s.whatsapp.net')) {
      const [found] = (await sock.onWhatsApp(chat)) ?? [];
      if (!found?.exists) {
        emit({ type: 'sent', id, ok: false, gone: true });
        return;
      }
      known.add(chat);
    }
    await sock.sendPresenceUpdate('composing', chat).catch(() => {});
    await sock.sendMessage(chat, { text });
    emit({ type: 'sent', id, ok: true });
  } catch (error) {
    note(`send failed: ${error?.message ?? error}`);
    emit({ type: 'sent', id, ok: false });
  }
  await sleep(SEND_GAP_MS);
}

// ---- what a message says --------------------------------------------------------------------------------------
function textOf(message) {
  const m = message?.ephemeralMessage?.message ?? message;
  return m?.conversation ?? m?.extendedTextMessage?.text ?? m?.imageMessage?.caption ?? m?.videoMessage?.caption ?? '';
}

function documentOf(message) {
  const m = message?.ephemeralMessage?.message ?? message;
  return m?.documentMessage ?? m?.documentWithCaptionMessage?.message?.documentMessage ?? null;
}

async function onMessage(msg, current) {
  const chat = msg.key?.remoteJid;
  if (!chat || msg.key.fromMe || !msg.message) return;
  if (!chat.endsWith('@s.whatsapp.net') && !chat.endsWith('@lid')) return; // no groups, no Status
  known.add(chat);
  const doc = documentOf(msg.message);
  if (doc) {
    const name = doc.fileName || 'cv';
    const size = Number(doc.fileLength || 0);
    if (!FILE_TYPES.test(doc.mimetype || '') && !/\.(pdf|docx|txt)$/i.test(name)) {
      emit({ type: 'message', chat, text: '' });
      return;
    }
    if (size > MAX_FILE) {
      emit({ type: 'file', chat, name, size });
      return;
    }
    try {
      const data = await downloadMediaMessage(msg, 'buffer', {}, { logger, reuploadRequest: current.updateMediaMessage });
      emit({ type: 'file', chat, name, size: data.length, data: Buffer.from(data).toString('base64') });
    } catch (error) {
      note(`could not download a file: ${error?.message ?? error}`);
      emit({ type: 'file', chat, name, size: 0, data: '' });
    }
    return;
  }
  emit({ type: 'message', chat, text: textOf(msg.message) });
}

// ---- the connection -------------------------------------------------------------------------------------------
function retire(old) {
  if (!old) return;
  try {
    old.ev.removeAllListeners('connection.update');
    old.ev.removeAllListeners('messages.upsert');
    old.ev.removeAllListeners('creds.update');
    old.end(undefined);
  } catch {
    // already closed
  }
}

async function connect() {
  retire(sock);
  // The login files are as good as a password: only this user may open the folder.
  try {
    mkdirSync(AUTH_DIR, { recursive: true, mode: 0o700 });
    chmodSync(AUTH_DIR, 0o700);
  } catch {
    // not fatal: the login still works
  }
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  let version;
  try {
    ({ version } = await fetchLatestBaileysVersion());
  } catch {
    // the library's built-in version is used
  }
  if (!state.creds.registered && !PAIRING_NUMBER) {
    note('This WhatsApp account is not linked yet. Set WHATSAPP_PAIRING_NUMBER (digits, with country code) and restart.');
    emit({ type: 'state', state: 'needs_pairing' });
    await new Promise(() => {}); // stay up and quiet, restarting would only repeat this
  }
  const current = makeWASocket({
    auth: state,
    version,
    logger,
    browser: Browsers.ubuntu('Chrome'),
    markOnlineOnConnect: false,
    syncFullHistory: false,
    printQRInTerminal: false, // the QR stays out of the logs; linking is done with a pairing code
  });
  sock = current;
  current.ev.on('creds.update', saveCreds);
  current.ev.on('messages.upsert', ({ messages, type }) => {
    if (type !== 'notify') return;
    for (const msg of messages) {
      onMessage(msg, current).catch((error) => note(`message failed: ${error?.message ?? error}`));
    }
  });
  current.ev.on('connection.update', async (update) => {
    if (current !== sock) return;
    const { connection, lastDisconnect, qr } = update;
    if (qr && !state.creds.registered && PAIRING_NUMBER && !pairingAsked) {
      pairingAsked = true;
      try {
        const code = await current.requestPairingCode(PAIRING_NUMBER);
        keepCode(code);
        emit({ type: 'pairing', code });
      } catch (error) {
        pairingAsked = false;
        note(`could not get a pairing code: ${error?.message ?? error}`);
      }
    }
    if (connection === 'open') {
      open = true;
      backoff = BACKOFF_FIRST_MS;
      pairingAsked = false;
      dropCode();
      emit({ type: 'state', state: 'open' });
    }
    if (connection === 'close') {
      open = false;
      const code = lastDisconnect?.error?.output?.statusCode;
      if (code === DisconnectReason.loggedOut) {
        emit({ type: 'state', state: 'logged_out' });
        retire(current);
        process.exit(0);
      }
      emit({ type: 'state', state: 'closed' });
      retire(current);
      // 515 is WhatsApp asking for a restart right after linking: do that at once. Anything else waits, longer each time.
      const wait = code === DisconnectReason.restartRequired ? 0 : backoff;
      backoff = Math.min(backoff * 2, BACKOFF_MAX_MS);
      note(`connection closed (${code ?? 'unknown'}), reconnecting in ${Math.round(wait / 1000)}s`);
      if (!stopping) setTimeout(() => run(), wait);
    }
  });
}

async function run() {
  try {
    await connect();
  } catch (error) {
    note(`could not start the connection: ${error?.message ?? error}`);
    open = false;
    const wait = backoff;
    backoff = Math.min(backoff * 2, BACKOFF_MAX_MS);
    if (!stopping) setTimeout(() => run(), wait);
  }
}

// ---- what Lucie asks for --------------------------------------------------------------------------------------
const lines = createInterface({ input: process.stdin });
lines.on('line', (line) => {
  let request;
  try {
    request = JSON.parse(line);
  } catch {
    return;
  }
  if (request?.type === 'send' && typeof request.chat === 'string' && typeof request.text === 'string') {
    queue = queue.then(() => deliver(request));
  } else if (request?.type === 'typing' && typeof request.chat === 'string' && open && sock) {
    sock.sendPresenceUpdate('composing', request.chat).catch(() => {});
  }
});
lines.on('close', () => shutdown()); // Lucie went away

function shutdown() {
  stopping = true;
  retire(sock);
  process.exit(0);
}
process.on('SIGTERM', shutdown);
process.on('SIGINT', shutdown);
process.on('unhandledRejection', (error) => note(`unhandled: ${error?.message ?? error}`));

run();
