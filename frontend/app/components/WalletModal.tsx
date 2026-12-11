"use client";
import {useEffect,useRef} from "react";
import {motion,useReducedMotion} from "framer-motion";
import {useWallet} from "@/lib/walletContext";
import UiIcon from "./UiIcon";
export default function WalletModal(){
 const {isModalOpen,closeModal,availableWallets,connect,isConnecting,error,openModal}=useWallet();
 const reduced=useReducedMotion();const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const dialog=ref.current;if(isModalOpen&&!dialog?.open)dialog?.showModal();if(!isModalOpen&&dialog?.open)dialog.close();},[isModalOpen]);
 return <dialog ref={ref} className="wallet-dialog" aria-labelledby="wallet-heading" onCancel={e=>{e.preventDefault();closeModal();}} onClick={e=>{if(e.target===e.currentTarget)closeModal();}}>
 {isModalOpen&&<motion.div initial={reduced?false:{opacity:0,y:8}} animate={{opacity:1,y:0}} className="wallet-dialog-content"><header><div className="wallet-icon"><UiIcon name="wallet" size={26}/></div><button aria-label="Close wallet selection" type="button" className="icon-button" onClick={closeModal}><UiIcon name="close"/></button></header><h2 id="wallet-heading">Connect a payout wallet</h2><p>Use a Cardano Preprod wallet to receive testnet payments. CleanTender never asks for your recovery phrase.</p><div className="callout info">The MVP uses platform-managed escrow signing. Your browser wallet supplies your payout address.</div>{error&&<p role="alert" className="err">{error}</p>}
 <div className="wallet-list-heading"><b>Installed wallets</b><button className="dash-secondary" type="button" onClick={openModal}><UiIcon name="refresh" size={16}/> Scan again</button></div>
 {!availableWallets.some(w=>w.isInstalled)&&<div className="dash-empty">No compatible extension detected. Install a Cardano wallet, select Preprod, then refresh this page.</div>}
 <div className="wallet-options">{availableWallets.filter(w=>w.isInstalled).map(w=><button className="wallet-option" type="button" key={w.key} disabled={isConnecting} onClick={()=>void connect(w.key).catch(()=>undefined)}><UiIcon name="wallet"/><span><b>{w.name}</b><small>Detected in your browser</small></span><strong>{isConnecting?"Connecting…":"Connect"}</strong></button>)}</div>
 {availableWallets.some(w=>!w.isInstalled)&&<><h3 className="wallet-list-heading">Get a wallet</h3><div className="wallet-options">{availableWallets.filter(w=>!w.isInstalled&&w.storeUrl).map(w=><a className="wallet-option" key={w.key} href={w.storeUrl} target="_blank" rel="noopener noreferrer"><UiIcon name="wallet"/><span><b>{w.name}</b><small>Not installed</small></span><UiIcon name="external"/></a>)}</div></>}
 </motion.div>}
 </dialog>;
}
