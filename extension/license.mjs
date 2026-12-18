// Public verifier only. Neither tokens nor user settings may select the issuer.
const issuer = { kty: 'EC', crv: 'P-256', x: 'sqHiXRMfI1RWjSycI0_aEAMAq4kloQFjGEfEeZdAD4s', y: 'Dvond-fPDTLldHsxakLRoOoG6-SIeIDVf5HL2vMfne4' };
const algorithm = { name: 'ECDSA', namedCurve: 'P-256' };

function decode(segment) {
  if (!/^[A-Za-z0-9_-]+$/.test(segment)) throw Error('Invalid encoding');
  const base64 = segment.replace(/-/g, '+').replace(/_/g, '/');
  const binary = atob(base64);
  if (btoa(binary).replace(/=+$/, '') !== base64) throw Error('Noncanonical encoding');
  return Uint8Array.from(binary, c => c.charCodeAt(0));
}

export async function verifyLicense(token) {
  if (typeof token !== 'string' || token.length > 4096) return false;
  try {
    const parts = token.split('.');
    if (parts.length !== 2) return false;
    const payload = decode(parts[0]), signature = decode(parts[1]);
    if (signature.length !== 64) return false;
    const key = await crypto.subtle.importKey('jwk', issuer, algorithm, false, ['verify']);
    const valid = await crypto.subtle.verify({name: 'ECDSA', hash: 'SHA-256'}, key, signature, payload);
    if (!valid) return false;
    const data = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(payload));
    return data?.version === 1 && data.product === 'slimshot-pdf' && data.tier === 'pro'
      && typeof data.id === 'string' && /^[a-zA-Z0-9_-]{8,128}$/.test(data.id);
  } catch {
    return false;
  }
}
