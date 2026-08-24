# Submission Checklist

## Verified in the repository

- [ ] Full backend suite passes from a clean install.
- [ ] Frontend lint and production build pass on Node.js 22.12+.
- [ ] Fresh-engine recall returns a dossier written by a previous engine.
- [ ] Deleting the memory database changes the legal award in the ablation test.
- [ ] Underwriting decisions change based on the recalled WARM-tier dossier.
- [ ] Mock receipts use `sim_...`, have no block, and have no explorer URL.
- [ ] Solidity 0.8.24 contract compiles.
- [ ] No committed private keys, wallet secrets, or live credentials.

## Required live evidence before submission

- [ ] Deploy `LexEscrow.sol` to Base Sepolia.
- [ ] Record the deployed contract address and verify bytecode on BaseScan.
- [ ] Approve testnet USDC for the escrow.
- [ ] Create and settle/adjudicate a mandate in `LEX_CHAIN_MODE=live`.
- [ ] Record a confirmed BaseScan transaction URL.
- [ ] Execute the x402 premium endpoint with a real EIP-3009 authorization.
- [ ] Record the confirmed x402 BaseScan transaction URL.
- [ ] Run `LEX_ACP_MODE=acp` with a whitelisted Virtuals seller wallet.
- [ ] Complete REQUEST → TRANSACTION → EVALUATION through Lex Arbiter.
- [ ] Record the Virtuals job/entity reference and any associated Base transaction.

## Demo material

- [ ] Record a 2–5 minute 1080p narrated walkthrough.
- [ ] Show cold-start recall, the 45% remembered ruling, the 20% amnesiac ruling, underwriting, and the clearly labeled dashboard modes.
- [ ] Show real BaseScan and Virtuals evidence only after the live flows are complete.
- [ ] Upload the video as an unlisted YouTube link or IPFS asset.

See [`judge.md`](judge.md) for the evidence map and pending live-proof slots.
