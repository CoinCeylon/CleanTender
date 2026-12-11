// Pure journal guard, shared by the opening script and offline tests.
export function requireSafeOpeningJournal(state, terms, suppliedContract, useMidnight, existed) {
  if (!state || typeof state !== 'object' || state.terms !== terms) {
    throw new Error('Tender terms changed after opening started. Reconcile the existing journal before changing deadlines.');
  }
  if (state.published) throw new Error('Journal already records publication. Reconcile the database and chain.');
  if (state.lockSubmitting && !state.escrowTx) throw new Error('Previous lock submission is uncertain. Reconcile Cardano before retrying.');
  if (suppliedContract && state.contract && suppliedContract !== state.contract) throw new Error('Supplied contract differs from the opening journal.');
  if (useMidnight && state.escrowTx && !state.contract && !suppliedContract) throw new Error('Existing escrow has no recorded Midnight address. Operator recovery required.');
  if (useMidnight && existed && !state.contract && !suppliedContract && state.deploySubmitting !== false) {
    throw new Error('Previous Midnight deployment is uncertain or uses a legacy journal. Operator reconciliation required; do not redeploy blindly.');
  }
}
