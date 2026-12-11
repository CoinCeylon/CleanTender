"use client";
import React, { createContext, useContext, useEffect, useState, useRef } from "react";
import { formatCardanoAddress } from "./bech32";

export type WalletInfo = {
  key: string;
  name: string;
  icon?: string;
  isInstalled: boolean;
  storeUrl?: string;
};

type WalletContextType = {
  isConnected: boolean;
  walletKey: string | null;
  walletName: string | null;
  address: string | null;
  shortAddress: string;
  network: string;
  balanceAda: string;
  isConnecting: boolean;
  error: string | null;
  isModalOpen: boolean;
  availableWallets: WalletInfo[];
  openModal: () => void;
  closeModal: () => void;
  connect: (walletKey: string) => Promise<void>;
  disconnect: () => void;
};

const DEMO_WALLET = {
  key: "demo",
  name: "Display-only demo",
  address: null,
  network: "Display only",
  balanceAda: "Demo only",
};

const KNOWN_WALLETS = [
  { key: "lace", name: "Lace Wallet", storeUrl: "https://www.lace.io/" },
  { key: "eternl", name: "Eternl", storeUrl: "https://eternl.io/" },
  { key: "nami", name: "Nami", storeUrl: "https://namiwallet.io/" },
];

const WalletContext = createContext<WalletContextType | null>(null);

/** CIP-30 getBalance() returns CBOR: either a plain coin amount or [coin, assets]. Returns lovelace. */
function lovelaceFromCbor(hex: string): bigint | null {
  const b = (hex.match(/../g) ?? []).map((h) => parseInt(h, 16));
  let i = 0;
  if ((b[0] >> 5) === 4) i = 1; // array: the coin is its first item
  const major = b[i] >> 5;
  const info = b[i] & 0x1f;
  if (major !== 0) return null;
  if (info < 24) return BigInt(info);
  const len = { 24: 1, 25: 2, 26: 4, 27: 8 }[info as 24 | 25 | 26 | 27];
  if (!len) return null;
  let v = BigInt(0);
  for (let k = 1; k <= len; k++) v = (v << BigInt(8)) | BigInt(b[i + k] ?? 0);
  return v;
}

function formatAda(lovelace: bigint | null): string {
  if (lovelace === null) return "—";
  return (Number(lovelace) / 1_000_000).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function WalletProvider({ children }: { children: React.ReactNode }) {
  const [isConnected, setIsConnected] = useState(false);
  const [walletKey, setWalletKey] = useState<string | null>(null);
  const [walletName, setWalletName] = useState<string | null>(null);
  const [address, setAddress] = useState<string | null>(null);
  const [network, setNetwork] = useState<string>("Cardano Preprod");
  const [balanceAda, setBalanceAda] = useState<string>("0");
  const [isConnecting, setIsConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [availableWallets, setAvailableWallets] = useState<WalletInfo[]>([]);

  const attempt=useRef(0);
  useEffect(()=>()=>{attempt.current++;},[]);
  // Scan window.cardano for CIP-30 injected wallets
  function scanWallets(): WalletInfo[] {
    const cardano = (window as unknown as {cardano?:Record<string,{name?:string;icon?:string;enable?:unknown}>}).cardano??{};
    const detected=Object.entries(cardano).filter(([,w])=>w&&typeof w.enable==="function").map(([key,w])=>({key,name:typeof w.name==="string"?w.name:key,isInstalled:true,storeUrl:KNOWN_WALLETS.find(k=>k.key===key)?.storeUrl}));
    return [...detected,...KNOWN_WALLETS.filter(w=>!detected.some(d=>d.key===w.key)).map(w=>({...w,isInstalled:false}))];
  }

  useEffect(() => {
    setAvailableWallets(scanWallets());
    const saved = sessionStorage.getItem("cleantender_wallet");
    // No automatic wallet permission prompt on page load. Reconnect explicitly.
    if(saved)sessionStorage.removeItem("cleantender_wallet");
  }, []);

  async function connect(key: string) {
    const version=++attempt.current;
    const owner=sessionStorage.getItem("cleantender_token");
    const current=()=>version===attempt.current&&owner===sessionStorage.getItem("cleantender_token");
    setIsConnecting(true);
    setError(null);

    if (key === "demo") {
      if (process.env.NEXT_PUBLIC_ENABLE_DEMO_LOGINS !== "true") { setIsConnecting(false); sessionStorage.removeItem("cleantender_wallet"); return; }
      setIsConnected(true);
      setWalletKey("demo");
      setWalletName(DEMO_WALLET.name);
      setAddress(DEMO_WALLET.address);
      setNetwork(DEMO_WALLET.network);
      setBalanceAda(DEMO_WALLET.balanceAda);
      setIsConnecting(false);
      setIsModalOpen(false);
      sessionStorage.setItem("cleantender_wallet", "demo");
      return;
    }

    try {
      const cardano = (window as unknown as { cardano?: Record<string, { enable: () => Promise<unknown> }> }).cardano;
      const walletObj = cardano?.[key];
      if (!walletObj) {
        throw new Error(`${key.toUpperCase()} extension is not installed. Please install a supported Cardano wallet.`);
      }

      const api = (await walletObj.enable()) as {
        getChangeAddress?: () => Promise<string>;
        getUsedAddresses?: () => Promise<string[]>;
        getNetworkId?: () => Promise<number>;
        getBalance?: () => Promise<string>;
      };

      let rawAddress = "";
      if (api.getChangeAddress) {
        rawAddress = await api.getChangeAddress();
      } else if (api.getUsedAddresses) {
        const addrs = await api.getUsedAddresses();
        rawAddress = addrs[0] ?? "";
      }

      const formatted = formatCardanoAddress(rawAddress);
      if(!formatted?.startsWith("addr_test1"))throw new Error("Use a Cardano Preprod payout address.");
      let net = "Cardano testnet (network not verified)";
      if (api.getNetworkId) {
        const netId = await api.getNetworkId();
        if (netId !== 0) throw new Error("Switch your wallet to Cardano testnet. Mainnet is not supported.");
        net = "Cardano testnet (select Preprod in wallet)";
      }

      if(!current())return;
      setIsConnected(true);
      setWalletKey(key);
      const wInfo = scanWallets().find((w) => w.key === key);
      setWalletName(wInfo ? wInfo.name : key);
      setAddress(formatted);
      setNetwork(net);
      let balance: bigint | null = null;
      try {
        if (api.getBalance) balance = lovelaceFromCbor(await api.getBalance());
      } catch {
        balance = null;
      }
      if(!current())return;
      setBalanceAda(formatAda(balance));
      setIsModalOpen(false);
      sessionStorage.setItem("cleantender_wallet", key);
    } catch (err) {
      if(current())setError(err instanceof Error ? err.message : typeof err==="object"&&err&&"info" in err?String(err.info):"Failed to connect wallet.");
      throw err;
    } finally {
      if(current())setIsConnecting(false);
    }
  }

  function disconnect() {
    attempt.current++;setIsConnecting(false);setError(null);setIsModalOpen(false);
    setIsConnected(false);
    setWalletKey(null);
    setWalletName(null);
    setAddress(null);
    setBalanceAda("0");
    sessionStorage.removeItem("cleantender_wallet");
  }

  const shortAddress = address ? `${address.slice(0, 10)}…${address.slice(-6)}` : "";

  return (
    <WalletContext.Provider
      value={{
        isConnected,
        walletKey,
        walletName,
        address,
        shortAddress,
        network,
        balanceAda,
        isConnecting,
        error,
        isModalOpen,
        availableWallets,
        openModal: () => {
          setAvailableWallets(scanWallets());
          setError(null);
          setIsModalOpen(true);
        },
        closeModal: () => setIsModalOpen(false),
        connect,
        disconnect,
      }}
    >
      {children}
    </WalletContext.Provider>
  );
}

export function useWallet() {
  const ctx = useContext(WalletContext);
  if (!ctx) throw new Error("useWallet must be used within a WalletProvider");
  return ctx;
}
