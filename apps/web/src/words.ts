// The rule results in plain words, used by every screen.
export const ACTION: Record<string, string> = {
  RECOMMEND_REVIEW: "Send to a person to refund",
  REQUEST_EVIDENCE: "Ask for more evidence",
  BLOCK_DUPLICATE: "Do not refund again",
  UPHOLD_DENIAL: "Keep the refusal",
  HOLD_UNLINKED: "Hold: item not matched to a parcel",
  HOLD_RECONCILIATION: "Hold: sort out an earlier refund or replacement",
}

export const GROUP: Record<string, string> = {
  mistake: "Refusal was a mistake",
  correct_refusal: "Refusal was right",
  unclear: "Not proven either way",
  none: "Not counted",
}
