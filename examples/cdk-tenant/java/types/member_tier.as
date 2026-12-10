// Shared member-tier rules, saved in the company's script library as MemberTier.
// Tools that open or route cases can reuse these instead of repeating them.
const MEMBER_TIERS = ["STANDARD", "PREMIER"];

function isPriorityTier(tier) {
  return tier === "PREMIER";
}
