// Clang 20.1.0 stores &ref instead of its value here in C++23 (LLVM PR 129952).
struct T { int i; };
extern const T& ref;
struct E { const T* p; };
extern const E table[];
const E table[] = {{&ref}};
