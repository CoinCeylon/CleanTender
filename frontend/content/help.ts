export const questions = [
  [
    'Accounts',
    'How do I get an account?',
    'Vendors can register directly. Buyers, auditors and administrators require a provisioned account. Local demo profiles are only available when the operator enables demo mode.',
    '/guide',
  ],
  [
    'Accounts',
    'Wrong dashboard or old session after logout',
    'Sign out all sessions and sign in again. If the API is unreachable, local sign-out clears this tab but cannot revoke server sessions. Use independent browser profiles for multiple demo users, and never clear private bid receipts before exporting a backup.',
    '/guide/vendor',
  ],
  [
    'Wallets',
    'My wallet is not detected',
    'Install and unlock a compatible CIP-30 Cardano wallet extension (such as Lace), allow access to this site and reopen the wallet selector. In private browsing, extension permissions must be enabled manually.',
    '/guide/vendor#step-3',
  ],
  [
    'Wallets',
    'Switch wallet to Cardano testnet / Mainnet not supported',
    'Select Cardano Preprod in your wallet extension—not Mainnet or Preview. The connector checks the network ID but cannot distinguish Preview from Preprod using CIP-30 alone.',
    '/guide/vendor#step-3',
  ],
  [
    'Wallets',
    'Does a buyer need to connect a wallet?',
    'No. This MVP uses platform-managed testnet funding and signing wallets for buyer escrow creation, while vendors connect a Cardano Preprod wallet as their payout identity. Never share or upload wallet recovery phrases.',
    '/privacy',
  ],
  [
    'Bids',
    'Who can see my bid price?',
    'During the active bidding window, public records show only cryptographic commitments and bidder keys—never prices. Your bid amount becomes public only after a valid reveal once the deadline passes.',
    '/guide/vendor#step-4',
  ],
  [
    'Bids',
    'I lost my bid receipt',
    'Import your exported version 3 JSON receipt file in Private bid receipts or the reveal form. Without the original secret nonce and bid amount, a sealed commitment cannot be reconstructed. Keep your receipt confidential until reveal.',
    '/guide/vendor#step-5',
  ],
  [
    'Bids',
    'I missed the reveal deadline',
    'A bid without a valid reveal before the reveal window closes cannot win. Online bidding and reveal windows may close slightly ahead of on-chain cutoffs to allow proof generation.',
    '/guide/vendor#step-5',
  ],
  [
    'Accounts',
    'How do I edit my profile or change my password?',
    'Open the account menu and choose My account. Changing a password invalidates existing sessions. Contact an administrator for email or role updates.',
    '/account',
  ],
  [
    'Transactions',
    'The auditor requested changes',
    'Open the awarded contract, review the auditor feedback and coordinate a revised deliverable submission with the supplier. Escrow release requires both buyer and auditor approvals.',
    '/guide/buyer',
  ],
  [
    'Contracts',
    'How do I find out who won?',
    'After a recorded award, authorized participants can view the linked winning supplier in the contract workspace, while public award records appear in Transparency.',
    '/guide/buyer',
  ],
  [
    'Contracts',
    'How do I submit work?',
    'Open My contracts as the winning vendor, go to Deliverables, select a pending milestone and submit a description with supporting evidence. Payment unlocks once both buyer and auditor approve.',
    '/guide/vendor',
  ],
  [
    'Safety',
    'Can I use real ADA?',
    'No. CleanTender is a testnet hackathon prototype operating on Cardano Preprod. Do not send real mainnet ADA or use this deployment for real-money procurement.',
    '/privacy',
  ],
] as const;

export const groups = ['All', 'Accounts', 'Wallets', 'Bids', 'Transactions', 'Contracts', 'Safety'];