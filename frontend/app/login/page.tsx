"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import PageHeader from "../components/PageHeader";
import SiteHeader from "../components/SiteHeader";
import { useAuth } from "@/lib/authContext";
import { request } from "@/lib/api";

type DemoProfile={role:string;label:string;email:string;sub:string};

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [demoProfiles,setDemoProfiles]=useState<DemoProfile[]>([]);
  const [showPassword,setShowPassword]=useState(false);
  useEffect(() => {
    let active = true;
    request<{ demo_accounts_enabled: boolean }>("/config/chain")
      .then(async config => { if(config.demo_accounts_enabled){const profiles=await request<DemoProfile[]>("/auth/demo-profiles");if(active)setDemoProfiles(profiles);} })
      .catch(() => { /* Normal sign-in still available if configuration cannot be read. */ });
    return () => { active = false; };
  }, []);

  async function handleLogin(targetEmail: string, targetPass: string, demo=false) {
    setError("");
    setLoading(true);
    try {
      const user = await login(targetEmail, targetPass, demo);
      router.replace(`/dashboard/${user.role}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to sign in.");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email || !password) return setError("Please enter your email and password.");
    handleLogin(email, password);
  }

  return (
    <>
    <SiteHeader />
    <main className="container page page-narrow auth-page">
      <PageHeader title="Sign In to CleanTender" intro="Sign in with your account. CleanTender automatically opens your assigned workspace." />

      <div className="auth-grid"><section className="auth-card"><span className="dash-kicker">YOUR ACCOUNT</span><h2>Welcome back.</h2><p className="muted">Access the workspace assigned to your account.</p>
      <form onSubmit={onSubmit} className="form" style={{ marginTop: 0 }} noValidate>
        <label className="field">
          Email address
          <input
            type="email" autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@organization.example"
          />
        </label>

        <label className="field">
          Password
          <input
            type={showPassword?"text":"password"} autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
          />
        </label>

        <button type="button" className="dash-secondary password-toggle" onClick={()=>setShowPassword(v=>!v)}>{showPassword?"Hide password":"Show password"}</button>
        {error && <p role="alert" className="err">{error}</p>}

        <button
          className="btn"
          type="submit"
          disabled={loading}
          style={{ border: 0, cursor: "pointer", justifySelf: "start", marginTop: 8 }}
        >
          {loading ? "Signing in…" : "Sign In"}
        </button>
      </form>

      <p className="auth-bottom">Forgot your password? Contact your authorized platform administrator for a reset. <Link href="/help" className="dash-link">Account help</Link></p><p className="auth-bottom">New supplier? <Link href="/register" className="dash-link">Create vendor account</Link></p></section><aside className="auth-side"><div className="auth-side-top"><span className="dash-kicker">CLEAN TENDER / TESTNET</span><h2>One account. One clear workspace.</h2><p>Buyers manage procurement, vendors compete, and independent reviewers verify eligible payments.</p></div>{demoProfiles.length>0&&<details className="demo-list" open><summary>Explore local demo profiles</summary>{error&&<p className="err" role="alert">{error}</p>}<p>Local demonstration only. Each profile opens its own workspace.</p>{demoProfiles.map(demo=><button type="button" className="demo-profile" key={demo.email} disabled={loading} onClick={()=>handleLogin(demo.email,"",true)}><span className={`account-avatar role-${demo.role}`}>{demo.role.slice(0,1).toUpperCase()}</span><span><b>{demo.label}</b><small>{demo.sub}</small></span><strong>Sign in →</strong></button>)}</details>}<Link className="auth-guide" href="/guide">Understand how CleanTender works →</Link></aside></div>
    </main>
    </>
  );
}
