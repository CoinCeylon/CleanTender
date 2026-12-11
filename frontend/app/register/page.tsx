"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import PageHeader from "../components/PageHeader";
import SiteHeader from "../components/SiteHeader";
import { useAuth, type UserRole } from "@/lib/authContext";
import { useWallet } from "@/lib/walletContext";

export default function RegisterPage() {
  const router = useRouter();
  const { register } = useAuth();
  const { address } = useWallet();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword,setShowPassword]=useState(false);
  const role: UserRole = "vendor";
  const [organization, setOrganization] = useState("");
  const [walletAddress, setWalletAddress] = useState(address || "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (!fullName.trim() || fullName.trim().length < 2) {
      return setError("Please enter your full name.");
    }
    if (!email.trim() || !email.includes("@")) {
      return setError("Please enter a valid email address.");
    }
    if (password.length < 12) {
      return setError("Password must be at least 12 characters.");
    }

    setLoading(true);
    try {
      await register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role,
        organization: organization.trim() || undefined,
        wallet_address: walletAddress.trim() || undefined,
      });
      router.replace("/dashboard/vendor");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
    <SiteHeader />
    <main className="container page page-narrow auth-page">
      <PageHeader title="Create CleanTender Account" intro="Register as a vendor. Buyer, auditor and administrator accounts are provisioned by an administrator." />

      <div className="auth-grid"><section className="auth-card"><span className="dash-kicker">SUPPLIER REGISTRATION</span><h2>Join the marketplace.</h2><form onSubmit={onSubmit} className="form" noValidate>
        <label className="field">
          Full Name
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="e.g. Dr. Malik Jayasuriya"
          />
        </label>

        <label className="field">
          Organization / Entity
          <input
            value={organization}
            onChange={(e) => setOrganization(e.target.value)}
            placeholder="e.g. Apex Engineering Ltd"
          />
        </label>

        <label className="field">
          Email address
          <input
            type="email" autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="e.g. name@agency.gov"
          />
        </label>

        <label className="field">
          Password
          <input
            type={showPassword?"text":"password"} autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 12 characters"
          />
        </label>

        <label className="field">
          Cardano Wallet Address (Optional)
          <input
            value={walletAddress}
            onChange={(e) => setWalletAddress(e.target.value)}
            placeholder="addr_test1..."
            spellCheck={false}
          />
        </label>

        <button type="button" className="dash-secondary password-toggle" onClick={()=>setShowPassword(v=>!v)}>{showPassword?"Hide password":"Show password"}</button><p className="muted" aria-live="polite">{password.length>=12?"Minimum password length met.":"Use at least 12 characters; a unique passphrase is recommended."}</p>{error && <p role="alert" className="err">{error}</p>}

        <button
          className="btn"
          type="submit"
          disabled={loading}
          style={{ border: 0, cursor: "pointer", justifySelf: "start", marginTop: 8 }}
        >
          {loading ? "Creating account…" : "Register Account"}
        </button>
      </form>

      <p className="muted sm" style={{ marginTop: 24 }}>
        Already have an account? <Link href="/login" className="link sm">Sign in here</Link>
      </p></section><aside className="auth-side"><div className="auth-side-top"><span className="dash-kicker">FOR SUPPLIERS</span><h2>Compete with confidence.</h2><p>Find opportunities, protect your bid price during bidding and follow payments after approval.</p></div><div className="auth-side-details"><h3>What happens next?</h3><ol><li>1. Create your account.</li><li>2. Find a relevant tender.</li><li>3. Connect a testnet payout wallet and save your bid receipt.</li></ol><p>Do not provide a wallet recovery phrase or use real funds.</p><Link className="auth-guide" href="/help">Registration help →</Link></div></aside></div>
    </main>
    </>
  );
}
