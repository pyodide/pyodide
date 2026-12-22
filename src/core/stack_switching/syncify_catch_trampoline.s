# Pseudocode:
#
#   __externref_t syncify_catch_trampoline(__externref_t p, __externref_t state) {
#     try {
#       return suspendForPromise(p, state);
#     } catch (JSTag error) {
#       return set_syncify_error(error, state);
#     }
#   }
#
# See discussion in suspenders.c

.tagtype JSTag externref

.functype suspendForPromise (externref, externref) -> (externref)

.functype set_syncify_error (externref, externref) -> (externref)

.section .text.syncify_catch_trampoline,"",@
.globl syncify_catch_trampoline
syncify_catch_trampoline:
  .functype syncify_catch_trampoline (externref, externref) -> (externref)
  try externref
    local.get 0
    local.get 1
    call suspendForPromise
  catch JSTag
    local.get 1
    call set_syncify_error
  end_try
  end_function
