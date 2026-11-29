# ADB-006D / ADB-008C-D — request completion and participant evidence
2026-11-29. Static C export analysis, no new hardware or NSO execution.
Prior baseline CI 46213201324 and API CI 46213619364 success.

## Request completion candidates
- 01396898 (blob 4c924ae917694e04c47250ad3d1acd7307758893): consumes descriptor +90, virtual +28 of +58, and optional +78 virtual+20 payload. Builds packet with +10/+14 source fields, actor index +16 compared to active participant +473, and chooses table slot 2/3 based on short +14. Final indirect target is indexed by DAT_04175390. No field tile mutation established.
- 0139534C (4fbbf5c7ee76a74d2b41c1455eedbbdd1510b932): sets +28 bit0 then bit1 when guards pass; participant +473 flags at +48 and comparison +472 select call 01391F64(param+30,4) and 013925C4 versus update participant bit mask +A0.
- 01391F64 (243ff0c53b5c4a8224fa21c94f75971817d9411b): copies descriptor contents and command byte into virtual object after predicate; not proof of actual map write.
- 013925C4 (9cc19f72bd9c536d65885b00d1d6ce6136fa1534): branches by participant/session counts to 013922F4 or 01DB1DF0, reads virtual +30/+38. Packet contents and field mutation not yet bound to the original pickup item identity.
- 024834E0 (5c150b1e637b5c50715a5eb6e1549320392e7403): writes player action descriptor, sends operation 0x82, conditional TransformFieldCount event. This is an action/count clue, not proof of item removal.
- Original EventFlow Obj_Radio_RadioGymnastics includes EventFlowQueryNetAllVisitorIsBestFriend; SNPC_dod_20_Airport_InetHost includes EntryPoint_BestFriend. Query existence is not evidence that pickup uses it. Do not translate participant index/bitmask to best friend permission.
- Exact 01396898 virtual target, field tile mutation, permission callback and transaction persistence still unresolved. Prior StartSave 11-state evidence retained; no new save mode producer proven.

## Listing policy
Separate encyclopedia display / catalog draft / storefront publish / order acceptance / auto-delivery.
All 11178 item definitions remain encyclopedia-visible. 454 internal category items excluded from drafts; 10724 other definitions can only be drafts, always review. 123 quest/special/event items receive special-category reason, not a game-level prohibition. Unknown names/images, raw flags, special quantity, DLC and collaboration generate distinct review reasons. All 417 villagers visible; ordinary 407 draft candidates, 10 collaboration blocked from moveout product drafts. Counts derived from pinned SQLite. All publish/order/auto-delivery false, including forged can_auto_deliver=1. This SDK is not an authorization server. Server-owned approval, price, stock, versioned fulfillment proof and transaction evidence required before real activation. No production edits.
