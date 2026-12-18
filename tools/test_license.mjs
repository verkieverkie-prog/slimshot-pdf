// Use an in-memory QA issuer. No private key is exported or saved.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {webcrypto} from 'node:crypto';
const source=await readFile(new URL('../extension/license.mjs',import.meta.url),'utf8');
const algo={name:'ECDSA',namedCurve:'P-256'}, sig={name:'ECDSA',hash:'SHA-256'};
const pair=()=>webcrypto.subtle.generateKey(algo,false,['sign','verify']);
const keys=await pair(),other=await pair();
const pub=await webcrypto.subtle.exportKey('jwk',keys.publicKey);
const testSource=source.replace(/const issuer = [^;]+;/,`const issuer = ${JSON.stringify(pub)};`);
assert.notEqual(source,testSource);
const {verifyLicense}=await import('data:text/javascript;base64,'+Buffer.from(testSource).toString('base64'));
const product={version:1,product:'slimshot-pdf',tier:'pro',id:'fixture123'};
const b64=b=>Buffer.from(b).toString('base64url');
async function token(data,key=keys.privateKey){const raw=Buffer.from(JSON.stringify(data));return b64(raw)+'.'+b64(await webcrypto.subtle.sign(sig,key,raw));}
const valid=await token(product);
assert.equal(await verifyLicense(valid),true);
assert.equal(await verifyLicense(await token(product,other.privateKey)),false);
assert.equal(await verifyLicense(await token({...product,product:'another'})),false);
assert.equal(await verifyLicense(b64(JSON.stringify({...product,id:'tampered123'}))+'.'+valid.split('.')[1]),false);
assert.equal(await verifyLicense(''),false);
const prod=await import('../extension/license.mjs');assert.equal(await prod.verifyLicense(valid),false);
console.log('PASS: ephemeral issuer accepted only correct product/signature; production module rejected the QA license.');
