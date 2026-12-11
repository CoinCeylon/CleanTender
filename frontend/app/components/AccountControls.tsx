"use client";
import Link from "next/link";
import { useAuth } from "@/lib/authContext";
import UserNav from "./UserNav";
import WalletButton from "./WalletButton";

/**
 * Right side of the header.
 * Signed out: Sign in + Register (the wallet is not useful before you have a role).
 * Signed in:  account menu + wallet (vendors need it for payouts, buyers for the escrow).
 */
export default function AccountControls() {
  const { user, isLoading } = useAuth();

  if(isLoading) return <span className="muted sm">Checking session…</span>;
  if (!user) {
    return (
      <div className="nav-actions">
        <Link href="/login" className="nav-signin">
          Sign in
        </Link>
        <Link href="/register" className="btn btn-sm">
          Join as vendor
        </Link>
      </div>
    );
  }

  return (
    <div className="nav-actions">
      <UserNav />
      {(user.role === "vendor") && <WalletButton />}
    </div>
  );
}
