# ACNH 3.0.3 — SearchRecordIdentityCore V7.3

## V7.2 independent acceptance
[46816316596](https://github.com/969981/ACNH_Resources/actions/runs/46816316596) success, head295456e60babd5f37573f9b6383d8a4a2b3d4f41. Actual downloaded [artifact15573052183](https://github.com/969981/ACNH_Resources/actions/runs/46816316596/artifacts/15573052183), 6036 bytes, ZIP testzip returned None, computed SHA256 bcbd56e113a7e22640bd43e454b05fde2ec6a5c5d4e61837eaaf2d6eb168eaf0 equals published digest. JSON: 12 range hashes1404B, 12 slots, three C blobs, 31 direct edges, three helper windows, 236 exact-offset candidates. Of these 50 use base register31 (SP in unsigned memory instructions), 186 other registers, zero ADD-immediate matches; none are in [3770000,3790000). This is a coverage defect of the single-instruction scan, not absence of composite consumers.

## ARRIVAL-394G: register-based address formation
Original accepted copy-dispatch and reset windows use MOVZ W8,imm16 followed by ADD X0,X19,X8, not a single immediate ADD. Known controls (Main RVA, hex): copy 3772354:+20D8,3772368:+5130,377237C:+6438; reset3770DCC:+20D8,3770E0C:+5130,3770E4C:+6438. A local bounded text-pattern inspection of four historical artifacts (15572611370,15570259639,15569312802,15572581434) found 16 MOV+ADD pairs within four following words. That preliminary count is not the output of the new whole-text scanner. Includes known construction, reset and copy paths, and additional candidate helper calls.
Independent C exports classify selected calls:
- 1BA5194 and 1BA55C0 call1CC04C (002cc04c.c), writes wrapper+381/+382 bytes.
- 37710D8 calls1CC0F4 (002cc0f4.c), writes wrapper+378 halfword.
- 3772434 calls1CC034 (002cc034.c), tail helper20A258 (0030a258.c), writes leaf+0C DWORD.
- 3772570 calls1CC058 (002cc058.c), validates input and writes wrapper+278 via lower text copy helper.
- 37725C0 calls1524C0 (002524c0.c), validates nonempty bounded input and copies to wrapper+10 via lower helper.
- 3B09E20 calls144768 (00244768.c), writes a separate bounded byte buffer at wrapper+C38, and byte length at+8.
These writes are not direct target identity payload readers. C source hashes pinned in new script. Construction candidate 3770C3C forms X21 rather than X0, so do not automatically assign the subsequent call's receiver. No actual values read or recorded. Main RVA = Ghidra VA minus 0x100000.

## New extraction
[Script](../Scripts/acnh303_join_payload_address_forms.py) commit271c21c16a0de8300f22bd83f64c140665809802, [workflow](../.github/workflows/acnh303-join-payload-address-forms.yml) commit f7f29f7847df78cb4abf4a4aacaa1aca5024e6fd, exact remote readbacks. Initial create encountered concurrent branch update 409, retried without overwriting other work. Seven C source hashes and six known native address-form positive controls. Scan MOVZ W/X immediate16 shift0 and ADD Xd,Xn,Xm LSL0 within six following words, stopping on explicit branch/call or observed constant register clobber, with Capstone and NSO/ELF mirror windows. Candidate formation does not prove receiver provenance, CFG, dynamic call, or data direction; not exhaustive (MOVK, multiple ADD, indirect/indexed forms omitted). CI pending. Next inspect actual candidates, identify true payload readers and distinguish them from configuration helpers; no independent target generation or active-field identity yet. No production changes, live tests or real identity values. runtime_verified=false; production_eligible=false.
