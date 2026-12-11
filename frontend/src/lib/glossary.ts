/** Plain-language meanings for the words a newcomer meets. One place, so the landing page and the app say the same thing. */
export interface Entry { term: string; plain: string }

export const GLOSSARY: Record<string, Entry> = {
  gtin: { term: "GTIN", plain: "The product's barcode number. Its last digit is a check digit, which catches typing mistakes." },
  udi: { term: "UDI", plain: "Unique Device Identifier. A code printed and barcoded on a medical device label so that the exact product can be identified and traced." },
  hash: { term: "Fingerprint (hash)", plain: "A short code worked out from a piece of data. Change the data even slightly and the code changes completely, so it works like a tamper-evident seal." },
  audit: { term: "Audit trail", plain: "The permanent record of who did what and when. Entries are added one after another and cannot be quietly changed or removed." },
  draft: { term: "Draft", plain: "A new version of a label, prepared for a change and not yet approved." },
  finding: { term: "Finding", plain: "A problem a check found on a draft, together with the rule it breaks." },
  review: { term: "Review", plain: "A person looks at what changed on each label, then approves or rejects it." },
  release: { term: "Release", plain: "The last step. Approved labels are bundled into one signed package." },
  market: { term: "Market", plain: "A country or region where the product is sold. Each has its own labelling rules." },
  rulebase: { term: "Rule base", plain: "The list of rules the checks use. Each rule says where it comes from." },
  plm: { term: "PLM", plain: "Product lifecycle management: the system where a company keeps its product records." },
};

export const ROLE_PLAIN: Record<string, string> = {
  regulatory: "Keeps track of the rules and decides what a change means for the labels.",
  labeling_engineer: "Prepares the new label versions and fixes anything the checks flag.",
  qa_reviewer: "Looks at each change and approves or rejects it. Cannot approve their own work.",
  auditor: "Reads and verifies the record. Does not change anything.",
  admin: "Looks after accounts and the rule base.",
};
