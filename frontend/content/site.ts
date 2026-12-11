/** Editable public website copy. No secrets, private operator instructions or fabricated activity. */
export const brand = {
  name: 'CleanTender', company: 'Horosyx', team: 'Team Horous',
  tagline: 'Procurement, with a clearer way forward.',
  description: 'A testnet procurement platform for sealed bidding, documented awards and milestone-based payments.',
  projectStatus: 'Hackathon prototype · Testnet only',
  // TODO(owner): supply confirmed details. Empty values are deliberately not rendered.
  contactEmail: '', website: '', socialLinks: [] as {label:string;href:string}[],
  members: [{name:'Achintha Sewmina Gamage',role:'Project credit',initials:'AS',photo:'',bio:'',github:'Sewmina-as',profileUrl:'https://github.com/Sewmina-as'}],
};
export const navigation = [ ['Explore','/tenders'], ['Public records','/transparency'], ['How it works','/guide'], ['About','/about'], ['Help','/help'] ] as const;
export const footerCopy = {title:"Ready for a clearer process?",description:"Find an opportunity or learn how to participate.",action:"Get started",credits:"Project credits"};
export const footerGroups = [
  {title:'Explore',links:[['Tender marketplace','/tenders'],['Public records','/transparency'],['How it works','/guide']]},
  {title:'Get started',links:[['Buyer guide','/guide/buyer'],['Vendor guide','/guide/vendor'],['Visitor guide','/guide/visitor'],['Help centre','/help']]},
  {title:'Horosyx',links:[['About & team','/about'],['Privacy & safety','/privacy'],['Accessibility','/accessibility']]},
];
export const home = {
  eyebrow:'A NEW APPROACH TO PROCUREMENT', headline:['Fair competition.','Clear decisions.'],
  intro:'Publish opportunities, compete with confidential bids and follow awarded contracts through delivery and payment. One place for buyers, suppliers and independent reviewers.',
  primary:'Explore tenders', secondary:'See how it works', signedIn:'My workspace',
  artLabel:'SEALED BIDS / VERIFIED AWARDS', artCaption:'Illustration of the procurement lifecycle',
  manifesto:{eyebrow:'THE IDEA',title:'Trust should be built into the process.',text:'A tender is more than a price. It is a series of decisions, obligations and payments. CleanTender brings those steps together, so participants can understand who does what and what has been recorded.'},
  features:[
    {number:'01',icon:'lock',tag:'CONFIDENTIAL BIDDING',title:'Compete on your terms.',text:'A sealed bid records a commitment rather than an amount. Suppliers reveal their original bid when the bidding window has closed.',link:'Learn about sealed bids',href:'/guide/vendor',tone:'violet'},
    {number:'02',icon:'approvals',tag:'ACCOUNTABLE CONTRACTS',title:'Deliver with confidence.',text:'After an award, authorized participants can identify the winning supplier, submit evidence and review milestones before payment.',link:'Explore the buyer journey',href:'/guide/buyer',tone:'aqua'},
    {number:'03',icon:'activity',tag:'PUBLIC RECORDS',title:'Follow the outcome.',text:'Explore published tender records and recorded awards. Inspect available transaction references instead of relying on a success message alone.',link:'View public records',href:'/transparency',tone:'blue'},
  ],
  stages:[
    {number:'01',title:'Publish',label:'Set the terms',text:'The buyer sets the scope, budget, milestones and deadlines. The platform coordinates testnet escrow and the bidding contract.',detail:'Published tender',icon:'tenders'},
    {number:'02',title:'Bid',label:'Keep the price sealed',text:'Suppliers send a commitment and save their private receipt. Bid amounts are not publicly shown during bidding.',detail:'Commitment recorded',icon:'lock'},
    {number:'03',title:'Award',label:'Reveal and verify',text:'Suppliers reveal their original bids. Midnight verifies eligible bids; the platform records the winning result and identifies the linked supplier when available.',detail:'Verified award record',icon:'outcomes'},
    {number:'04',title:'Deliver',label:'Review the work',text:'The winning supplier submits evidence. The buyer reviews it and the assigned auditor independently authorizes eligible milestones.',detail:'Independent review',icon:'approvals'},
    {number:'05',title:'Settle',label:'Follow the payment',text:'Authorized payments are processed using Cardano testnet escrow. Recorded transactions and eligible refunds can be inspected.',detail:'Recorded settlement',icon:'payments'},
  ],
  roles:[
    {role:'buyer',title:'I need to procure',text:'Create tenders, manage awarded suppliers and review delivery.',href:'/guide/buyer',icon:'tenders'},
    {role:'vendor',title:'I want to supply',text:'Find opportunities, submit sealed bids and manage contracts.',href:'/guide/vendor',icon:'wallet'},
    {role:'visitor',title:'I want to understand',text:'Browse published opportunities and inspect recorded outcomes.',href:'/guide/visitor',icon:'search'},
  ],
  networks:[{name:'Midnight',description:'Bid commitments and eligible winner selection',href:'https://midnight.network/'},{name:'Cardano',description:'Testnet escrow and milestone payments',href:'https://cardano.org/'}],
  limits:'CleanTender is a testnet prototype. It uses platform-managed signing wallets and a trusted relay; the database operator can access the private bid-account association. It does not provide independent cross-chain proofs or real-money procurement.',
  sections:{process:{eyebrow:'THE PROCESS',title:['From opportunity','to outcome.'],description:'Five steps, distinct responsibilities. Explore each stage without needing to understand the underlying networks.'},market:{eyebrow:'LIVE MARKETPLACE',title:['Find your next','opportunity.'],description:'Explore published tenders directly from the installation.',action:'Browse all tenders'},technology:{eyebrow:'THE TECHNOLOGY',title:['Two networks.','One workflow.'],action:'Understand privacy & safety'},help:{eyebrow:'GET STARTED',primary:'Read the guides',secondary:'Visit help centre'}},
  help:{title:'Your first step starts here.',text:'Choose a role guide for step-by-step instructions, or find answers to wallet, bid receipt and transaction questions.'},
};
export const about = {
  eyebrow:'ABOUT HOROSYX',title:'Make trust verifiable.',intro:'CleanTender is a procurement technology project by Team Horous, under the Horosyx brand. We are exploring how confidential bidding and documented decisions can support a clearer procurement process.',
  vision:{title:'A fairer way to compete.',text:'We envision a process in which suppliers can compete on their offers, procurement teams can explain decisions and the public can follow published outcomes.'},
  mission:{title:'Make the complex understandable.',text:'Bring sealed bids, documented awards, evidence review and milestone settlement into one accessible service, without requiring users to understand blockchain internals.'},
  principles:[{title:'Fair competition',text:'Separate bid submission from price disclosure.',icon:'lock'},{title:'Accountability',text:'Separate delivery review, independent authorization and recorded payment.',icon:'approvals'},{title:'Clarity',text:'Show the next action, responsible role and recorded status in plain language.',icon:'tenders'}],
  status:'A hackathon prototype using Midnight and Cardano Preprod. Not a production procurement service. Legal compliance, independent cross-chain verification and real-money operation are not established.',
  // TODO(owner): replace with confirmed project history, member roles, photo URLs and support details.
  history:'',
};
