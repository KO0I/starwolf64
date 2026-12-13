import {readZip,canonicalZip} from './zip.mjs';
import {sha256} from './files.mjs';

const enc=new TextEncoder();
const asciiJSON=value=>JSON.stringify(value).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
const compare=(a,b)=>{const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0));for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return x[i]-y[i];return x.length-y.length;};

export async function archiveDigest(bytes){
  const files=await readZip(bytes),records=[];
  for(const name of [...files.keys()].sort(compare))records.push([name,await sha256(files.get(name))]);
  return sha256(enc.encode(asciiJSON(records)));
}

export async function verifyArchive(archive,manifest){
  const {name}=archive;
  // Raw hashes from a peer or an imported ZIP are never the trust anchor.
  const expected=manifest.archiveHashes?.[name];
  let bytes=archive.bytes,hash=await sha256(bytes);
  if(expected?.sha256===hash && expected.size===bytes.length)
    return {name,bytes,sha256:hash};
  bytes=await canonicalZip(bytes);
  hash=await sha256(bytes);
  if(expected?.sha256!==hash || expected.size!==bytes.length){
    // Older/native bundles can use a different compressor. Verify their contents
    // against the release manifest before admitting that representation.
    if(await archiveDigest(bytes)!==manifest.archiveDigests?.[name])
      throw Error('These game files do not match this version.');
  }
  return {name,bytes,sha256:hash};
}
