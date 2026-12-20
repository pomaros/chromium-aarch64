// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include <cstdio>
#include <cstring>
#include <memory>
#include "include/libplatform/libplatform.h"
#include "include/v8-version-string.h"
#include "include/v8.h"

static bool Evaluate(v8::Isolate* isolate) {
  v8::Isolate::Scope entered(isolate);
  v8::HandleScope handles(isolate);
  auto context = v8::Context::New(isolate);
  if (context.IsEmpty()) return false;
  v8::Context::Scope active(context);
  auto source = v8::String::NewFromUtf8Literal(
      isolate, "[3, 5, 6].map(x => x * 3).reduce((a, b) => a + b, 0)");
  v8::Local<v8::Script> script;
  v8::Local<v8::Value> result;
  return v8::Script::Compile(context, source).ToLocal(&script) &&
         script->Run(context).ToLocal(&result) && result->IsInt32() &&
         result.As<v8::Int32>()->Value() == 42;
}

int main(int, char** argv) {
  if (std::strcmp(v8::V8::GetVersion(), V8_VERSION_STRING)) return 1;
  v8::V8::SetFlagsFromString("--jitless --single-threaded");
  if (!v8::V8::InitializeICUDefaultLocation(argv[0])) return 2;
  auto platform = v8::platform::NewSingleThreadedDefaultPlatform();
  v8::V8::InitializePlatform(platform.get());
  if (!v8::V8::Initialize()) return 3;
  std::unique_ptr<v8::ArrayBuffer::Allocator> allocator(
      v8::ArrayBuffer::Allocator::NewDefaultAllocator());
  v8::Isolate::CreateParams params;
  params.array_buffer_allocator = allocator.get();
  auto* isolate = v8::Isolate::New(params);
  if (!isolate) return 4;
  bool ok = Evaluate(isolate);
  isolate->Dispose();
  v8::V8::Dispose();
  v8::V8::DisposePlatform();
  if (!ok) return 5;
  std::printf("V8 %s JavaScript 42\n", V8_VERSION_STRING);
  return 0;
}
