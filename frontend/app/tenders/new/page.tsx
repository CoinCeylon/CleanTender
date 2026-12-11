"use client";
import { useState } from "react";
import Link from "next/link";
import RoleHelp from "../../components/RoleHelp";
import UiIcon from "../../components/UiIcon";
import { useRouter } from "next/navigation";
import { createTender } from "@/lib/api";
import { useAuth } from "@/lib/authContext";
import PageHeader from "../../components/PageHeader";
import SiteHeader from "../../components/SiteHeader";

// Convert decimal input exactly (no floating-point monetary rounding or parseFloat suffixes).
const toLovelace = (ada: string) => {
  const clean = ada.trim();
  if (!clean) return 0;
  if (!/^\d+(\.\d{1,6})?$/.test(clean)) return NaN;
  const [whole, fraction = ""] = clean.split(".");
  const value = Number(whole) * 1_000_000 + Number(fraction.padEnd(6, "0"));
  return Number.isSafeInteger(value) ? value : NaN;
};
const localDate = (minutes: number) => {
  const date = new Date(Date.now() + minutes * 60_000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
};

export default function NewTenderPage() {
  const router = useRouter();
  const { user, isLoading } = useAuth();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [qualifications,setQualifications]=useState("");
  const [category, setCategory] = useState("construction");
  const [budget, setBudget] = useState("");
  const [biddingEnd, setBiddingEnd] = useState("");
  const [revealEnd, setRevealEnd] = useState("");
  const [milestones, setMilestones] = useState(["", "", ""]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [autoPublish, setAutoPublish] = useState(true);

  const total = milestones.reduce((sum, m) => sum + toLovelace(m), 0);
  const budgetLovelace = toLovelace(budget);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (user?.role !== "buyer") return setError("Sign in as a buyer to create a tender.");
    if (title.trim().length < 3) return setError("Give the tender a title (at least 3 characters).");
    if (!Number.isSafeInteger(budgetLovelace) || budgetLovelace <= 0) return setError("Enter a budget above 0.");
    if (!biddingEnd || !revealEnd) return setError("Choose both deadlines.");
    if (new Date(biddingEnd).getTime() <= Date.now()) return setError("The bidding deadline must be in the future.");
    if (new Date(revealEnd) <= new Date(biddingEnd)) return setError("The reveal deadline must be after the bidding deadline.");
    if (milestones.some(m => !Number.isSafeInteger(toLovelace(m)))) return setError("Use valid ADA amounts with up to six decimal places.");
    const parts = milestones.filter((m) => toLovelace(m) > 0);
    if (parts.length === 0) return setError("Add at least one milestone.");
    if (total !== budgetLovelace) return setError("The milestones must add up to the budget.");

    setSaving(true);
    try {
      const tender = await createTender({
        title: title.trim(),
        description,
        qualification_requirements:qualifications,
        category,
        budget_lovelace: budgetLovelace,
        bidding_end: new Date(biddingEnd).toISOString(),
        reveal_end: new Date(revealEnd).toISOString(),
        auto_publish: autoPublish,
        milestones: parts.map((m) => ({ amount_lovelace: toLovelace(m) })),
      });
      router.push(`/tenders/${tender.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the tender.");
      setSaving(false);
    }
  }

  return (
    <>
    <SiteHeader />
    <main className="container page create-page">
      <PageHeader
        back={{ href: "/tenders", label: "Tenders" }}
        title="New tender"
        intro="Set the budget, the two deadlines and how the money is paid out by milestone."
      />

      {isLoading?<div className="dash-skeleton" aria-label="Checking account"/>:user?.role!=="buyer"?<section className="dash-panel"><h2>Buyer access required</h2><p>Only buyers create procurement opportunities. {user?"Switch to a buyer account to continue.":"Sign in with your buyer account."}</p><Link className="btn" href={user?`/dashboard/${user.role}`:"/login"}>{user?"Return to my workspace":"Sign in"}</Link></section>:null}
      {user?.role === "buyer" && <RoleHelp role="buyer" compact/>}
      {user?.role === "buyer" && <div className="callout info" style={{marginBottom: 20}}>
        <b>Need a sample for the hackathon?</b> Fill a fresh example tender; this does not publish or spend anything until you submit.
        <p><button type="button" className="dash-secondary" onClick={() => {
          setTitle("Solar Power Installation for a Public Hospital");
          setDescription("Supply, install and inspect a solar power system. Example procurement for the local testnet demonstration.");
          setCategory("construction"); setBudget("10"); setMilestones(["2", "3", "5"]);
          setBiddingEnd(localDate(45)); setRevealEnd(localDate(85)); setAutoPublish(false); setError("");
        }}>Fill example draft</button></p>
      </div>}
      {user?.role==="buyer"&&<form onSubmit={onSubmit} className="form create-form" noValidate>
        <div className="form-stage"><span>01</span><div><h2>Describe the work</h2><p>Help suppliers understand what you need.</p></div></div>
        <label className="field">Title
          <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
        </label>
        <label className="field">Description
          <textarea rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <label className="field">Supplier qualifications (optional)<textarea rows={3} maxLength={12000} value={qualifications} onChange={e=>setQualifications(e.target.value)} placeholder="Required licenses, experience, certificates or delivery capability"/><small>These are published requirements, not automated supplier certification.</small></label>
        <div className="row2">
          <label className="field">Category
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {["construction", "goods", "services", "grant", "other"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label className="field">Budget (ADA)
            <input inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="10" />
          </label>
        </div>
        <div className="form-stage"><span>02</span><div><h2>Set the deadlines</h2><p>Allow enough time for suppliers to bid and reveal. Times are in your device’s local time zone.</p></div></div>
        <div className="row2">
          <label className="field">Bidding closes
            <input type="datetime-local" value={biddingEnd} onChange={(e) => setBiddingEnd(e.target.value)} />
          </label>
          <label className="field">Reveal ends
            <input type="datetime-local" value={revealEnd} onChange={(e) => setRevealEnd(e.target.value)} />
          </label>
        </div>

        <div className="form-stage"><span>03</span><div><h2>Plan the payments</h2><p>Split the budget into amounts paid after work is approved.</p></div></div>
        <fieldset className="field" style={{ border: 0, padding: 0 }}>
          <legend>Milestones (ADA)</legend>
          {milestones.map((m, i) => (
            <div className="milestone-input" key={i}><input
              inputMode="decimal"
              aria-label={`Milestone ${i + 1}`}
              value={m}
              placeholder={`Milestone ${i + 1}`}
              onChange={(e) => setMilestones(milestones.map((x, j) => (j === i ? e.target.value : x)))}
            /><button type="button" className="dash-secondary" disabled={milestones.length<=1} onClick={()=>setMilestones(milestones.filter((_,j)=>j!==i))} aria-label={`Remove milestone ${i+1}`}>Remove</button></div>
          ))}
          <button
            type="button"
            className="dash-secondary"
            style={{ justifySelf: "start" }}
            onClick={() => setMilestones([...milestones, ""])}
          >
            <UiIcon name="plus" size={18}/> Add milestone
          </button>
          <small className="muted">
            Total {(total / 1_000_000).toLocaleString()} of {(budgetLovelace / 1_000_000).toLocaleString()} ADA
          </small>
        </fieldset>

        <div className="form-stage"><span>04</span><div><h2>Review and create</h2><p>Save a draft or request automatic publication.</p></div></div>
        <div className="create-summary"><span>Budget <b>{Number.isFinite(budgetLovelace)?(budgetLovelace/1e6).toLocaleString():"—"} ADA</b></span><span>Milestones <b>{Number.isFinite(total)?(total/1e6).toLocaleString():"—"} ADA</b></span><span className={budgetLovelace>0&&total===budgetLovelace?"summary-ok":"summary-neutral"}>{budgetLovelace>0&&total===budgetLovelace?"Amounts match":"Amounts must match"}</span></div>
        <label className="create-check"><input type="checkbox" checked={autoPublish} onChange={e => setAutoPublish(e.target.checked)} /> <span><b>Open automatically after creation</b><small>Assign an auditor, deploy the bidding contract and lock testnet funds from the platform wallet.</small></span></label>
        {error && <p role="alert" className="err">{error}</p>}
        <button className="btn" type="submit" disabled={saving} style={{ border: 0, cursor: "pointer", justifySelf: "start" }}>
          {saving ? "Creating…" : autoPublish?"Create and request opening":"Save tender draft"}
        </button>
      </form>}
    </main>
    </>
  );
}
