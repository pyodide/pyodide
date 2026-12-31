;; This module is needed because Clang/llvm is unable to generate the wasm GC
;; instructions and types we need. My pipe dream is to implement the needed
;; primitives into llvm. But that will be a lot of work.
;;
;; After linking, we use wasm-merge to merge this module into the main module,
;; see the dist/pyodide.asm.mjs rule in the Makefile.
;;
;; We define two sentinel values here: the error marker and the "no value"
;; marker. They need to have distinct types so that we can tell them apart with
;; ref.test but aside from that the type is not important.
(module
  (type $error_struct (struct))
  (type $novalue_struct (struct (field i8)))

  (func (export "Jsv_GetError_import") (result externref)
    struct.new_default $error_struct
    extern.convert_any
  )

  (func (export "JsvError_Check") (param $input externref) (result i32)
    local.get $input
    any.convert_extern
    ref.test (ref $error_struct)
  )

  (func (export "Jsv_GetNoValue_import") (result externref)
    struct.new_default $novalue_struct
    extern.convert_any
  )

  (func (export "JsvNoValue_Check") (param $input externref) (result i32)
    local.get $input
    any.convert_extern
    ref.test (ref $novalue_struct)
  )
)
