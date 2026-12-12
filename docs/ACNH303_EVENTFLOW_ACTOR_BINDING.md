# EventFlowCore V1.6 — actor binding experiment and full regression

V1.5 run 46441408054 / artifact 15390685036: 50 of 53 compile failures recovered, 50 reparse, 19 strict rooted graph equal, 31 different, 3 failed. Combined historical coverage: 872/875 compile, 593 strict graph equal, 279 different, 3 failed. This is not a new independent full regression.

All three actual remaining errors concern the EnterGarden actor parameter mechanism:
- NNPC_Spot_WherearenGarden: unexpected token actor, flow EnterGarden(Main: actor, Sub: actor).
- SNPC_mnc_02_WherearenGarden: SubNpc not defined in VisitTalk.
- SNPC_mnc_10_WherearenEvent_HouseEdit: SubNpc not defined in VisitTalk_FristEdit.
Original decoded graph confirms local node 80 and cross-file nodes 66/98 and 11 respectively pass ActorIdentifier values, not Argument strings. Original dynamic actor identifiers are MainNpc[EnterGarden(Main)] and SubNpc[EnterGarden(Sub)], with argument names Main and Sub.

Experimental patch changes the decompiler's ActorMarker output to explicit actor('name','secondary') and dynamic actor secondary names to quoted complete identifiers. The compiler accepts the actor type and explicit literal, writes tag 12 with two string pointers, and reconstructs dynamic binding pointers and entry index using the named exported entry. This last mapping must be checked against original raw metadata; the current rooted graph comparator does not verify actor argument entry index. Unresolved binding errors remain errors. No global bypass of undefined variables. Patches apply only to pinned upstream revisions, with exact context guards. Existing AnyType patch is applied first.

CI runs the three targeted files and then a fresh 875-file regression, saving actual diagnostics and all results separately. Green job means report generation succeeded, not that all files passed. Never overwrite original resources; metadata and runtime equivalence remain unverified. The experimental syntax is not upstream-standard EVFL.
