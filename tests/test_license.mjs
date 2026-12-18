import assert from 'node:assert/strict';
import {createHash, createPublicKey, webcrypto} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {verifyLicense as releaseVerify} from '../extension/license.mjs';

// Non-extractable, ephemeral QA keys only. No production signing path exists here.
globalThis.crypto ??= webcrypto;
const source = await readFile(new URL('../extension/license.mjs', import.meta.url), 'utf8');
const publicPEM = /const issuer = ([^;]+);/;
const keyForCheck = await import('data:text/javascript,' + encodeURIComponent(source + '\nexport {issuer};'));
assert.deepEqual(Object.keys(keyForCheck.issuer).sort(), ['crv','kty','x','y']);
const der = createPublicKey({key:keyForCheck.issuer, format:'jwk'}).export({format:'der',type:'spki'});
assert.equal(createHash('sha256').update(der).digest('hex'), '788fada245237bd0a0cf7ab14b0b9da8fde89a48aa7492866b9de6756911d1bd');
const {crv,kty,x,y} = keyForCheck.issuer;
assert.equal(createHash('sha256').update(JSON.stringify({crv,kty,x,y})).digest('base64url'), '3YXYpoI_yLwXOlNBoi7gw_z5Wz7mKgZNAandQkNEmRw');
const pair = () => webcrypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'}, false, ['sign','verify']);
const [keys, other] = await Promise.all([pair(), pair()]);
const pub = await webcrypto.subtle.exportKey('jwk', keys.publicKey);
const patched = source.replace(publicPEM, `const issuer = ${JSON.stringify(pub)};`);
assert.notEqual(source, patched);
const {verifyLicense} = await import('data:text/javascript,' + encodeURIComponent(patched));
const claims = {version:1,product:'slimshot-pdf',tier:'pro',id:'synthetic123'};
const b64 = b => Buffer.from(b).toString('base64url');
async function fixture(data, privateKey = keys.privateKey) {
  const payload = Buffer.from(JSON.stringify(data));
  const sig = await webcrypto.subtle.sign({name:'ECDSA',hash:'SHA-256'}, privateKey, payload);
  return b64(payload) + '.' + b64(sig);
}
const valid = await fixture(claims);
assert.equal(await verifyLicense(valid), true);
assert.equal(await releaseVerify(valid), false);
for (const invalid of [await fixture(claims, other.privateKey), await fixture({...claims, tier:'free'}),
  await fixture({...claims,version:2}), await fixture({...claims,product:'different'}), await fixture({...claims,id:'x'}),
  b64(JSON.stringify({...claims,id:'otherfake'})) + '.' + valid.split('.')[1], valid + '=', valid + '.x',
  '', undefined, null, '!', 'a'.repeat(4097)]) {
  assert.equal(await verifyLicense(invalid), false);
}
console.log('PASS: release pin matches SPKI fingerprint, release rejects QA token; test issuer accepts valid claims only and rejects malformed, tampered, wrong-key and wrong-product licenses.');
