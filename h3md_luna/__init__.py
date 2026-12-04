"""Vendored Luna-H3-Sampler engine (two-pass MiniMax H3 sampling, SelfLift lift, learned H3 latent upscaler).

Source: Luna-H3-Sampler by lunaaispace-eng, commit c5c67294f29a2422db4d107deca48c20942d5710 (2026-10-29); that
repository is closed, the engine is now maintained in https://github.com/lunaaispace-eng/Luna-MinimaxH3.
luna_lift.py is unchanged.  luna_two_pass.py and luna_upscaler.py are MODIFIED by H3MD (list: ../NOTICE.md, section 4).
License: GPL-3.0 (same license as H3MD, see ../LICENSE).  luna_upscaler.py contains MIT-licensed code adapted from
LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler; see THIRD_PARTY_NOTICES.md in this folder.
H3MD calls these modules through h3md_sampler.py.  A problem in H3MD's additions is H3MD's, not the engine's:
report it at https://github.com/1113800942/comfy-h3md-director/issues.
"""
LUNA_COMMIT = "c5c67294f29a2422db4d107deca48c20942d5710"
