// Isolated Docker test fixture. Run inside stock 2.3.3 with no mounted gateway data.
import express from 'express';
import {registerMessagingRoutes} from './src/routes/api/messaging.js';
import {registerSessionRoutes} from './src/routes/api/session.js';
import {getSession} from './src/session.js';
import {registerAckListener} from './src/whatsapp/events/ack.js';
import {EventEmitter} from 'node:events';
import {getStatusFromReceiptType} from '@whiskeysockets/baileys';

const s = getSession('secondary');
s.sock = { ev: new EventEmitter() };
s.isConnected = true;
registerAckListener(s);
for (const id of ['one', 'two', 'three', 'four', 'five', 'seven', 'eight']) {
  const key = { id, remoteJid: '123@lid', fromMe: false };
  s.messageStore.set(id, {key, pushName: 'Maya', message: {conversation: 'test preview'}});
}
for (const [id, name] of [['21','Leo'],['22','Ava'],['23','Sam']]) {
  const key = {id, remoteJid: id + '@lid', fromMe: false};
  s.messageStore.set(id, {key, pushName: name, message: {conversation: 'private'}});
}
s.messageStore.set('six', {key: {id:'six', remoteJid:'24@lid', fromMe:false}, pushName:'Leo', message:{conversation:'hello'}});
const app = express();
app.use(express.json());
registerMessagingRoutes(app);
registerSessionRoutes(app);
app.post('/test/read/:id', (req, res) => {
  const key = s.messageStore.get(req.params.id).key;
  s.sock.ev.emit('messages.update', [{key, update: {status: getStatusFromReceiptType('read-self')}}]);
  res.sendStatus(200);
});
app.listen(18766);
