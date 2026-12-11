'use client';
import {useEffect,useState} from 'react';
export type Appearance='light'|'dark'|'system';
export const themeKey='cleantender_appearance';
export default function ThemeControl(){
 const [value,setValue]=useState<Appearance>('system');
 useEffect(()=>{const mq=window.matchMedia('(prefers-color-scheme: dark)'); const apply=()=>{let pref:Appearance='system';try{const v=localStorage.getItem(themeKey);if(v==='light'||v==='dark')pref=v;}catch{}setValue(pref);document.documentElement.dataset.theme=pref==='system'?(mq.matches?'dark':'light'):pref;};apply();mq.addEventListener('change',apply);window.addEventListener('storage',apply);return()=>{mq.removeEventListener('change',apply);window.removeEventListener('storage',apply);};},[]);
 function change(pref:Appearance){setValue(pref);try{localStorage.setItem(themeKey,pref)}catch{}document.documentElement.dataset.theme=pref==='system'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):pref;}
 return <label className="appearance-control" title="Appearance"><span aria-hidden="true">{value==='dark'?'◐':value==='light'?'☀':'◑'}</span><select value={value} aria-label="Appearance" onChange={e=>change(e.target.value as Appearance)}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label>;
}
