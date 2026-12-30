PYODIDE_ROOT=$(abspath ..)
include ../Makefile.envs

ROOT=$(abspath .)

PYTHON_CFLAGS=$(CFLAGS_BASE) -DPY_CALL_TRAMPOLINE

PYBUILD=$(CPYTHONROOT)/build/Python-$(PYVERSION)
PYINSTALL=$(CPYTHONINSTALL)
PYTARBALL=$(ROOT)/downloads/Python-$(PYVERSION).tgz
PYLIB=libpython$(PYMAJOR).$(PYMINOR)$(CPYTHON_ABI_FLAGS).a

FFIBUILD=$(ROOT)/build/libffi
LIBFFIREPO=https://github.com/libffi/libffi
# v3.8.1
LIBFFI_COMMIT=de7afe7aa9e8ab7ac36429428a7222caae1e7988

HIWIREBUILD=$(ROOT)/build/hiwire
HIWIREREPO=https://github.com/pyodide/hiwire
HIWIRE_COMMIT=6a1e67280a15d929ebeceee54a6358c9c8d5f697

LZMABUILD=$(ROOT)/build/lzma
LZMATARBALL=https://github.com/xz-mirror/xz/releases/download/v5.2.2/xz-5.2.2.tar.gz

ZSTDBUILD=$(ROOT)/build/zstd
ZSTDTARBALL=https://github.com/python/cpython-source-deps/archive/refs/tags/zstd-1.5.7.tar.gz

# Not mandatory, but try to match the version of SQLite used in Emscripten
# https://github.com/emscripten-core/emscripten/blob/4.0.9/tools/ports/sqlite3.py
SQLITE3BUILD=$(ROOT)/build/sqlite3
SQLITE3TARBALL=https://www.sqlite.org/2022/sqlite-autoconf-3390000.tar.gz

ifdef CPYTHON_DEBUG
	MAYBE_WITH_PYDEBUG=--with-pydebug
endif

# Experimental pthreads support, opt in with PYODIDE_PTHREADS=1.
# wasm-ld refuses to link shared memory if any object lacks the atomics and
# bulk-memory features, so every vendored static library needs -pthread too.
ifdef PYODIDE_PTHREADS
	MAYBE_ENABLE_WASM_PTHREADS=--enable-wasm-pthreads
	SQLITE_THREADSAFE_FLAG=--enable-threadsafe
	# The system malloc has one global lock. With pymalloc, each interpreter
	# that has its own GIL also has its own allocator state.
	PYMALLOC_FLAG=--with-pymalloc
else
	SQLITE_THREADSAFE_FLAG=--disable-threadsafe
	PYMALLOC_FLAG=--without-pymalloc
endif
SETUP_LOCAL_FILES=Setup.local $(if $(PYODIDE_PTHREADS),Setup.local.pthreads)

all: $(PYINSTALL)/lib/$(PYLIB) libffi libhiwire liblzma libzstd pkgconfig

libffi: $(PYINSTALL)/lib/libffi.a

libhiwire: $(PYINSTALL)/lib/libhiwire.a

liblzma: $(PYINSTALL)/lib/liblzma.a

libzstd: $(PYINSTALL)/lib/libzstd.a

libsqlite3: $(PYINSTALL)/lib/libsqlite3.a

.PHONY: sysconfigdata
sysconfigdata: $(PYBUILD)/$(PYLIB)
	# Generate sysconfigdata. It outputs into a subfolder of build/, and
	# the subfolder is written to pybuilddir.txt.
	cd $(PYBUILD) && _PYTHON_SYSCONFIGDATA_NAME=$(SYSCONFIG_NAME) _PYTHON_PROJECT_BASE=$(PYBUILD) $(HOSTPYTHON) -m sysconfig --generate-posix-vars
	$(eval PYBUILDDIR=$(PYBUILD)/`cat $(PYBUILD)/pybuilddir.txt`)
	PYODIDE_ROOT=$(PYODIDE_ROOT) PYTHONPATH=$(PYBUILDDIR) python$(PYMAJOR).$(PYMINOR) adjust_sysconfig.py
	# Generate build-details.json into the same pybuilddir. This is included in
	# the CPython `build_wasm` target, but not in our custom build. It must be
	# generated before the copies below.
	emmake make -C $(PYBUILD) build-details.json
	mkdir -p $(PYINSTALL)/lib/python$(PYMAJOR).$(PYMINOR)/
	mkdir -p $(SYSCONFIGDATA_DIR)
	cp $(PYBUILDDIR)/*.{py,json} $(PYINSTALL)/lib/python$(PYMAJOR).$(PYMINOR)/
	cp $(PYBUILDDIR)/*.{py,json} $(SYSCONFIGDATA_DIR)

PYVERSION_SHORT=$(PYMAJOR).$(PYMINOR)
PYLDVERSION=$(PYVERSION_SHORT)$(CPYTHON_ABI_FLAGS)
PYLIBPC=$(PYINSTALL)/lib/pkgconfig

# Install the pkg-config files for Python. They are not installed by the
# `inclinstall libinstall` targets that we use. Without them, pkg-config
# lookups for `python-3.X` (e.g., by meson) can find the host system's
# Python instead.
#
# The pkg-config files are generated with an absolute prefix. Replace it with
# a prefix relative to the location of the .pc file so that it stays correct
# when the cross-build environment is installed in a different location.
.PHONY: pkgconfig
pkgconfig: $(PYLIBPC)/python-$(PYLDVERSION).pc

# Same file names as CPython's `make install`, but as copies instead of
# symlinks.
PYLIBPC_ALIASES=python3 $(if $(CPYTHON_ABI_FLAGS),python-$(PYVERSION_SHORT))

$(PYLIBPC)/python-$(PYLDVERSION).pc: $(PYBUILD)/Makefile
	mkdir -p $(PYLIBPC)
	$(SED) -e 's|^prefix=.*|prefix=$${pcfiledir}/../..|' \
		$(PYBUILD)/Misc/python-embed.pc > $(PYLIBPC)/python-$(PYLDVERSION)-embed.pc
	$(SED) -e 's|^prefix=.*|prefix=$${pcfiledir}/../..|' \
		$(PYBUILD)/Misc/python.pc > $@
	for name in $(PYLIBPC_ALIASES); do \
		cp $@ $(PYLIBPC)/$$name.pc && \
		cp $(PYLIBPC)/python-$(PYLDVERSION)-embed.pc $(PYLIBPC)/$$name-embed.pc || exit 1; \
	done

LIBPYTHON_EXTRA_OBJECTS=$$(LIBMPDEC_OBJS) $$(LIBEXPAT_OBJS)

# Must run after libpython and sysconfigdata are built: it edits the Makefile
# those recipes read. Order-only so the phony target does not force a re-patch.
$(PYBUILD)/.patched_makefile: $(PYBUILD)/Makefile | $(PYBUILD)/$(PYLIB) sysconfigdata
	# Clear out libinstall deps (we build what we want explicitly first)
	cd $(PYBUILD) && $(SED) -i -e 's/libinstall:.*/libinstall:/' Makefile;
	cd $(PYBUILD) && $(SED) -i '/MODOBJS=/s/$$/ $(LIBPYTHON_EXTRA_OBJECTS)/' Makefile
	touch $(PYBUILD)/.patched_makefile

$(PYINSTALL)/lib/$(PYLIB): $(PYBUILD)/$(PYLIB) sysconfigdata $(PYBUILD)/.patched_makefile
	# Force re-archiving libpython so it picks up LIBPYTHON_EXTRA_OBJECTS.
	# Relying on mtimes is racy with 1-second resolution (make 3.81 on macOS)
	# when the extra objects compile within the same second (e.g. warm ccache).
	# This only reruns `ar`; object files are not rebuilt.
	rm -f $(PYBUILD)/$(PYLIB)
	CFLAGS="$(CFLAGS_BASE)" emmake make -C $(PYBUILD) CROSS_COMPILE=yes inclinstall libinstall $(PYLIB) -j $${PYODIDE_JOBS:-3}
	cp $(PYBUILD)/$(PYLIB) $(PYINSTALL)/lib/


.PHONY: rebuild
rebuild: sysconfigdata
	CFLAGS="$(CFLAGS_BASE)" emmake make -C $(PYBUILD) CROSS_COMPILE=yes inclinstall libinstall $(PYLIB) -j $${PYODIDE_JOBS:-3}
	cp $(PYBUILD)/$(PYLIB) $(PYINSTALL)/lib/


.PHONY: rebuild-all
rebuild-all:
# touching abstract.h is enough to force most stuff to be rebuilt...
	touch $(PYBUILD)/Include/abstract.h
	make rebuild


clean:
	-rm -fr $(ROOT)/build
	-rm -fr $(ROOT)/installs

clean-all: clean
	-rm -fr $(ROOT)/downloads


$(PYTARBALL):
	[ -d $(ROOT)/downloads ] || mkdir $(ROOT)/downloads
	wget -q -O $@ $(PYTHON_ARCHIVE_URL)
	@GOT_SHASUM=`shasum --algorithm 256 $(PYTARBALL) | cut -f1 -d' '` \
		&& (echo $$GOT_SHASUM | grep -q $(PYTHON_ARCHIVE_SHA256)) \
		|| (\
			   rm $@ \
			&& echo "Got unexpected shasum $$GOT_SHASUM" \
			&& echo "If you are updating the Python version, set PYTHON_ARCHIVE_SHA256 in Makefile.envs to this." \
			&& exit 1 \
		)


prepare-source: $(PYBUILD)/.patched

$(PYBUILD)/.patched: $(PYTARBALL)
	[ -d $(PYBUILD) ] || (mkdir -p $(dir $(PYBUILD)); tar -C $(dir $(PYBUILD)) -xf $(PYTARBALL))
	cat patches/*.patch | (cd $(PYBUILD) ; patch -p1)
	touch $@

$(PYINSTALL)/lib/libffi.a: $(PYBUILD)/.patched
	rm -rf $(FFIBUILD)
	mkdir -p $(FFIBUILD)
	(\
		cd $(FFIBUILD) \
		&& git init \
		&& git fetch --depth 1 $(LIBFFIREPO) $(LIBFFI_COMMIT) \
		&& git checkout FETCH_HEAD \
		&& TARGET_HOST=wasm32 EMCC_CFLAGS="$(PTHREAD_FLAG)" ./testsuite/emscripten/build.sh \
		&& make install \
	)
	cp $(FFIBUILD)/target/include/*.h $(PYBUILD)/Include/
	mkdir -p $(PYINSTALL)/lib
	cp $(FFIBUILD)/target/lib/libffi.a $(PYINSTALL)/lib/

$(PYINSTALL)/lib/libhiwire.a:
	rm -rf $(HIWIREBUILD)
	mkdir -p $(HIWIREBUILD)
	(\
		cd $(HIWIREBUILD) \
		&& git init \
		&& git fetch --depth 1 $(HIWIREREPO) $(HIWIRE_COMMIT) \
		&& git checkout FETCH_HEAD \
		&& CC=emcc EMSCRIPTEN_DEDUPLICATE=1 EXTERN_FAIL=1 EMCC_CFLAGS="$(PTHREAD_FLAG)" make \
	)
	mkdir -p $(PYINSTALL)/include
	cp -r $(HIWIREBUILD)/dist/lib $(PYINSTALL)/
	rm -rf $(PYINSTALL)/include/hiwire
	cp -r $(HIWIREBUILD)/dist/include/ $(PYINSTALL)/include/hiwire

$(PYINSTALL)/lib/liblzma.a:
	rm -rf $(LZMABUILD)
	mkdir -p $(LZMABUILD)
	(\
		cd $(LZMABUILD) \
		&& wget -q -O - $(LZMATARBALL) | tar -xz --strip-components=1 \
		&& emconfigure ./configure \
			CFLAGS="-fPIC -Os $(PTHREAD_FLAG)" \
			--disable-xz \
			--disable-xzdec \
			--disable-lzmadec \
			--disable-lzmainfo \
			--disable-lzma-links \
			--disable-scripts \
			--disable-doc \
			--enable-shared=no \
			--disable-dependency-tracking \
			--prefix=$(LZMABUILD)/dist \
		&& emmake make \
		&& emmake make install \
	)

	mkdir -p $(PYINSTALL)
	cp -r $(LZMABUILD)/dist/lib $(PYINSTALL)/
	rm -rf $(PYINSTALL)/include/lzma
	mkdir -p $(PYINSTALL)/include/lzma
	cp -r $(LZMABUILD)/dist/include/* $(PYINSTALL)/include/lzma

$(PYINSTALL)/lib/libzstd.a:
	rm -rf $(ZSTDBUILD)
	mkdir -p $(ZSTDBUILD)
	(\
		cd $(ZSTDBUILD) \
		&& wget -q -O - $(ZSTDTARBALL) | tar -xz --strip-components=1 \
		&& emcmake cmake build/cmake \
			-B build-wasm \
			-DCMAKE_BUILD_TYPE=MinSizeRel \
			-DCMAKE_C_FLAGS="-fPIC $(PTHREAD_FLAG)" \
			-DZSTD_BUILD_SHARED=OFF \
			-DZSTD_BUILD_STATIC=ON \
			-DZSTD_BUILD_PROGRAMS=OFF \
			-DZSTD_BUILD_TESTS=OFF \
			-DZSTD_BUILD_CONTRIB=OFF \
			-DZSTD_MULTITHREAD_SUPPORT=OFF \
			-DZSTD_LEGACY_SUPPORT=OFF \
			-DCMAKE_INSTALL_PREFIX=$(ZSTDBUILD)/dist \
		&& emmake make -C build-wasm \
		&& emmake make -C build-wasm install \
	)
	mkdir -p $(PYINSTALL)/lib
	rm -rf $(PYINSTALL)/include/zstd
	mkdir -p $(PYINSTALL)/include/zstd
	cp $(ZSTDBUILD)/dist/lib/libzstd.a $(PYINSTALL)/lib/
	cp -r $(ZSTDBUILD)/dist/include/* $(PYINSTALL)/include/zstd/

$(PYINSTALL)/lib/libsqlite3.a:
	rm -rf $(SQLITE3BUILD)
	mkdir -p $(SQLITE3BUILD)
	(\
		cd $(SQLITE3BUILD) \
		&& wget -q -O - $(SQLITE3TARBALL) | tar -xz --strip-components=1 \
		&& emconfigure ./configure \
			CFLAGS="-fPIC -Os $(PTHREAD_FLAG)" \
			--disable-readline \
			$(SQLITE_THREADSAFE_FLAG) \
			--disable-shared \
			--enable-static \
			--disable-static-shell \
			--disable-dependency-tracking \
			--prefix=$(SQLITE3BUILD)/dist \
		&& emmake make libsqlite3.la \
		&& emmake make install-libLTLIBRARIES install-includeHEADERS \
	)

	rm -rf $(PYINSTALL)/include/sqlite3
	mkdir -p $(PYINSTALL)/include/sqlite3
	mkdir -p $(PYINSTALL)/lib
	cp -r $(SQLITE3BUILD)/dist/lib/* $(PYINSTALL)/lib/
	cp -r $(SQLITE3BUILD)/dist/include/* $(PYINSTALL)/include/sqlite3


python-makefile: $(PYBUILD)/Makefile

CONFIG_SITE_FILE=./Tools/wasm/emscripten/config.site-wasm32-emscripten

$(PYBUILD)/Makefile: $(PYBUILD)/.patched $(PYINSTALL)/lib/libsqlite3.a
	# ac_cv_func_shutdown :
	#   Emscripten does not support shutdown syscall, but we want to enable it
	#   to enable shutdown method in NodeSockFS.
	cd $(PYBUILD) && $(SED) -i 's/^ac_cv_func_shutdown=no//' $(CONFIG_SITE_FILE)

	# --disable-test-modules :
	#   Don't link _testcapi and the other C test modules into the main module.
	#   The test package builds them as side modules.
	#
	# --enable-big-digits=30 :
	#   Python integers have "digits" of size 15 by default on systems with 32
	#   bit pointers and size 30 on systems with 16 bit pointers. Python uses
	#   "digits" of size 15 by default on systems with 32 bit pointers and size
	#   30 on systems with 16 bit pointers. WASM has 32 bit pointers so Python
	#   will default to the size 15 digits but WASM has native 64 bit arithmetic
	#   so it is more efficient to use 30 bit digits.
	#
	# LIBSQLITE3_CFLAGS / LIBSQLITE3_LIBS :
	#   Without these, configure checks the sqlite3 features against the
	#   Emscripten sqlite3 port (-sUSE_SQLITE3), which is built with
	#   SQLITE_OMIT_LOAD_EXTENSION. Point it to our own build of sqlite3, which
	#   is the one we actually link with, so that
	#   --enable-loadable-sqlite-extensions works.
	( \
		cd $(PYBUILD); \
		CONFIG_SITE=$(CONFIG_SITE_FILE) READELF=true emconfigure \
		  ./configure \
			  CFLAGS="${PYTHON_CFLAGS}" \
			  CPPFLAGS="-sUSE_BZIP2=1 -sUSE_ZLIB=1" \
			  PLATFORM_TRIPLET="$(PLATFORM_TRIPLET)" \
			  LIBSQLITE3_CFLAGS="-I$(PYINSTALL)/include/sqlite3" \
			  LIBSQLITE3_LIBS="-L$(PYINSTALL)/lib -lsqlite3" \
			  --enable-loadable-sqlite-extensions \
			  $(PYMALLOC_FLAG) \
			  --disable-shared \
			  --disable-ipv6 \
			  --enable-big-digits=30 \
			  --enable-optimizations \
			  --disable-test-modules \
			  --host=wasm32-unknown-emscripten\
			  --build=$(shell $(PYBUILD)/config.guess) \
			  --prefix=$(PYINSTALL)  \
			  --with-build-python=$$(which python$(PYMAJOR).$(PYMINOR)) \
			  $(MAYBE_WITH_PYDEBUG) \
			  $(MAYBE_ENABLE_WASM_PTHREADS) \
	)


# pyconfig.h is generated by configure together with the Makefile.
$(PYBUILD)/pyconfig.h: $(PYBUILD)/Makefile ;

$(PYBUILD)/Modules/Setup.local: $(SETUP_LOCAL_FILES) | $(PYBUILD)/.patched
	cat $(SETUP_LOCAL_FILES) > $(PYBUILD)/Modules/Setup.local

$(PYBUILD)/$(PYLIB): $(PYBUILD)/Makefile $(PYBUILD)/pyconfig.h $(PYBUILD)/Modules/Setup.local $(PYINSTALL)/lib/libffi.a $(PYINSTALL)/lib/liblzma.a $(PYINSTALL)/lib/libsqlite3.a $(PYINSTALL)/lib/libzstd.a
	cat $(SETUP_LOCAL_FILES) > $(PYBUILD)/Modules/Setup.local
	( \
		cd $(PYBUILD); \
		make regen-frozen; \
		emmake make CROSS_COMPILE=yes $(PYLIB) -j $${PYODIDE_JOBS:-3} \
	)
	touch $(PYBUILD)/$(PYLIB)
