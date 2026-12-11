'use client';
import {useState} from 'react';
/** Public GitHub avatar, with an accessible, network-independent initials fallback. */
export default function TeamAvatar({username,initials}:{username:string;initials:string}){
 const [failed,setFailed]=useState(false);
 return <span className="ct-team-avatar" aria-hidden="true">{initials}{username&&!failed&&<img src={`https://github.com/${encodeURIComponent(username)}.png?size=160`} width={80} height={80} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={()=>setFailed(true)}/>}</span>;
}
