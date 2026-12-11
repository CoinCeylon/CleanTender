'use client';
import {useEffect,useRef,useState} from 'react';
import {ledgerScene} from '@/content/ledgerScene';

type Props = {paused: boolean; onReady: (ready: boolean) => void};

/** Progressive enhancement: original SVG remains visible until WebGL renders. */
export default function LedgerArtwork({paused,onReady}:Props) {
  const host = useRef<HTMLDivElement>(null);
  const controls = useRef<{setPaused:(v:boolean)=>void;dispose:()=>void}|null>(null);
  const pausedRef = useRef(paused);
  const [ready,setReady] = useState(false);
  useEffect(()=>{pausedRef.current=paused;controls.current?.setPaused(paused);},[paused]);
  useEffect(()=>{
    if(process.env.NEXT_PUBLIC_ENABLE_3D==='false') return;
    const media=window.matchMedia(`(min-width: ${ledgerScene.minWidth}px) and (prefers-reduced-motion: no-preference)`);
    let alive=true,generation=0;
    function clear(){generation++;controls.current?.dispose();controls.current=null;setReady(false);onReady(false);}
    async function sync(){
      clear();
      if(!media.matches||!host.current||!('WebGL2RenderingContext' in window))return;
      const token=generation;
      try{
        const {createLedgerScene}=await import('@/lib/visuals/ledgerScene');
        if(!alive||token!==generation||!host.current)return;
        controls.current=createLedgerScene(host.current,()=>{if(alive&&token===generation){setReady(true);onReady(true);}},()=>{if(alive&&token===generation){setReady(false);onReady(false);}});
        controls.current.setPaused(pausedRef.current);
      }catch{if(alive&&token===generation){setReady(false);onReady(false);}}
    }
    void sync();media.addEventListener('change',sync);
    return()=>{alive=false;generation++;media.removeEventListener('change',sync);controls.current?.dispose();controls.current=null;};
  },[onReady]);
  return <div ref={host} className="ledger-3d" data-ready={ready?'true':'false'} aria-hidden="true"/>;
}
