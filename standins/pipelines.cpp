/* Sits between Mesa and Windows' libd3d12.so in the helper that draws on the PC's graphics card. Windows takes about 30 ms to prepare a
   shader for the card, so iDrive froze for up to a second whenever a new page opened, after every start. This notes what was prepared, in
   the file EVO_PIPELINES, and prepares it all at the next start on several processor cores, while iDrive still loads.
   (Windows can also give out the finished results to keep them. With NVIDIA's driver 581.32 that crashes.) */
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <future>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <dlfcn.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wsl/winadapter.h>
#include <directx/d3d12.h>
#include <dxguids/dxguids.h>

template <class F> static F *real(const char *name) {
  static void *windows = dlopen("/usr/lib/wsl/lib/libd3d12.so", RTLD_NOW | RTLD_LOCAL);
  F *f = windows ? (F *)dlsym(windows, name) : nullptr;
  if (!f) { fprintf(stderr, "pipelines: no %s in Windows' libd3d12.so\n", name); abort(); }
  return f;
}
/* put our function into an object's table of functions; before: the one that was there */
template <class F> static void replace(void *object, int place, F *ours, F *&before) {
  void **table = *(void ***)object;
  if (table[place] == (void *)ours) return;
  long page = sysconf(_SC_PAGESIZE); char *start = (char *)((size_t)&table[place] & -page);
  if (mprotect(start, (char *)&table[place + 1] - start, PROT_READ | PROT_WRITE)) return;
  before = (F *)table[place]; table[place] = (void *)ours;
}
/* places in the tables of ID3D12DeviceFactory, ID3D12Device and ID3D12Device2 */
enum { FACTORY_CREATE_DEVICE = 9, DEVICE_CREATE_ROOT_SIGNATURE = 16, DEVICE_CREATE_PIPELINE = 47 };
static const GUID DEVICE_FACTORY = {0x114863bf, 0xc386, 0x4aee, {0xb3, 0x9d, 0x8f, 0x0b, 0xbb, 0x06, 0x29, 0x55}}; /* CLSID_D3D12DeviceFactory */
typedef HRESULT CreateDevice(ID3D12DeviceFactory *, IUnknown *, D3D_FEATURE_LEVEL, REFIID, void **);
typedef HRESULT CreateRootSignature(ID3D12Device *, UINT, const void *, SIZE_T, REFIID, void **);
typedef HRESULT CreatePipeline(ID3D12Device2 *, const D3D12_PIPELINE_STATE_STREAM_DESC *, REFIID, void **);
static CreateDevice *create_device;
static CreateRootSignature *create_root_signature;
static CreatePipeline *create_pipeline;
static ID3D12Device2 *device;
static FILE *file; /* one note after the other: size, then the note */
static std::mutex lock;
static std::map<void *, std::string> root_signatures; /* what each was made from */
static std::map<std::string, std::shared_future<ID3D12PipelineState *>> pipelines; /* note -> what was prepared from it; stays until the end */

/* A note is Windows' description of a pipeline in one piece: everything it points to is behind it, and its pointers count from its start.
   Layout: size of the description, number of pointers, their places, description, what they point to. The first pointer is the root signature.
   The description is a row of parts, each with its type before it. The gaps between their fields hold leftovers, so they stay zero in the note */
struct Note {
  std::string data; std::vector<unsigned> pointers; const char *from; bool complete = false;
  Note(const D3D12_PIPELINE_STATE_STREAM_DESC &d) : data(d.SizeInBytes, 0), pointers(1), from((const char *)d.pPipelineStateSubobjectStream) {
    for (size_t at = 0; at + 8 <= d.SizeInBytes; at = (at + 7) & ~7ULL) if (!part(at)) return;
    complete = pointers[0]; }
  std::string text(unsigned size) const { unsigned head[2] = {size, (unsigned)pointers.size()}; return std::string((const char *)head, sizeof head) + std::string((const char *)pointers.data(), pointers.size() * 4) + data; }
  void copy(size_t at, size_t length) { memcpy(&data[at], from + at, length); }
  size_t point(size_t place, const void *what, size_t length) {
    data.resize((data.size() + 7) & ~7ULL); unsigned long long to = data.size(); data.append((const char *)what, length); memcpy(&data[place], &to, sizeof to); return to; }
  template <class T> T get(size_t at) const { T value; memcpy(&value, from + at, sizeof value); return value; }
  /* one part; moves at behind it. False: something that iDrive doesn't use */
  bool part(size_t &at) {
    int type = get<int>(at); copy(at, 4); size_t plain = at + 4, wide = at + 8; /* where the part begins: with pointers in it, at the next 8 bytes */
    switch (type) {
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_ROOT_SIGNATURE: {
      auto known = root_signatures.find(get<void *>(wide)); if (known == root_signatures.end()) return false;
      pointers[0] = wide; point(wide, known->second.data(), known->second.size()); at = wide + 8; return true; }
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_VS: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_PS: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DS:
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_HS: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_GS: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_CS:
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_AS: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_MS: {
      auto code = get<D3D12_SHADER_BYTECODE>(wide); at = wide + sizeof code; if (!code.BytecodeLength) return true;
      copy(wide, sizeof code); pointers.push_back(wide); point(wide, code.pShaderBytecode, code.BytecodeLength); return true; }
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_INPUT_LAYOUT: {
      auto inputs = get<D3D12_INPUT_LAYOUT_DESC>(wide); at = wide + sizeof inputs; if (!inputs.NumElements) return true;
      copy(wide, 12); pointers.push_back(wide); size_t first = point(wide, inputs.pInputElementDescs, inputs.NumElements * sizeof(D3D12_INPUT_ELEMENT_DESC));
      for (UINT i = 0; i < inputs.NumElements; i++) { const char *name = inputs.pInputElementDescs[i].SemanticName;
        pointers.push_back(first + i * sizeof(D3D12_INPUT_ELEMENT_DESC)); point(pointers.back(), name, strlen(name) + 1); }
      return true; }
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_STREAM_OUTPUT: at = wide + sizeof(D3D12_STREAM_OUTPUT_DESC); return !get<D3D12_STREAM_OUTPUT_DESC>(wide).NumEntries;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_VIEW_INSTANCING: at = wide + sizeof(D3D12_VIEW_INSTANCING_DESC); return !get<D3D12_VIEW_INSTANCING_DESC>(wide).ViewInstanceCount;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_CACHED_PSO: at = wide + sizeof(D3D12_CACHED_PIPELINE_STATE); return !get<D3D12_CACHED_PIPELINE_STATE>(wide).CachedBlobSizeInBytes;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_BLEND: copy(plain, 8);
      for (int i = 0; i < 8; i++) copy(plain + 8 + i * sizeof(D3D12_RENDER_TARGET_BLEND_DESC), offsetof(D3D12_RENDER_TARGET_BLEND_DESC, RenderTargetWriteMask) + 1);
      at = plain + sizeof(D3D12_BLEND_DESC); return true;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL1: {
      size_t size = type == D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL ? sizeof(D3D12_DEPTH_STENCIL_DESC) : sizeof(D3D12_DEPTH_STENCIL_DESC1), face = offsetof(D3D12_DEPTH_STENCIL_DESC, FrontFace);
      copy(plain, offsetof(D3D12_DEPTH_STENCIL_DESC, StencilWriteMask) + 1); copy(plain + face, size - face); at = plain + size; return true; }
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL2: {
      size_t front = offsetof(D3D12_DEPTH_STENCIL_DESC2, FrontFace), back = offsetof(D3D12_DEPTH_STENCIL_DESC2, BackFace), used = offsetof(D3D12_DEPTH_STENCILOP_DESC1, StencilWriteMask) + 1, bounds = offsetof(D3D12_DEPTH_STENCIL_DESC2, DepthBoundsTestEnable);
      copy(plain, front + used); copy(plain + back, used); copy(plain + bounds, 4); at = plain + sizeof(D3D12_DEPTH_STENCIL_DESC2); return true; }
    }
    size_t size; /* the rest has no gaps and no pointers */
    switch (type) {
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RASTERIZER: size = sizeof(D3D12_RASTERIZER_DESC); break;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RASTERIZER1: size = sizeof(D3D12_RASTERIZER_DESC1); break;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RASTERIZER2: size = sizeof(D3D12_RASTERIZER_DESC2); break;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_RENDER_TARGET_FORMATS: size = sizeof(D3D12_RT_FORMAT_ARRAY); break;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_SAMPLE_DESC: size = sizeof(DXGI_SAMPLE_DESC); break;
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_SAMPLE_MASK: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_IB_STRIP_CUT_VALUE: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_PRIMITIVE_TOPOLOGY:
    case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_DEPTH_STENCIL_FORMAT: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_NODE_MASK: case D3D12_PIPELINE_STATE_SUBOBJECT_TYPE_FLAGS: size = 4; break;
    default: return false;
    }
    copy(plain, size); at = plain + size; return true;
  }
};

static ID3D12PipelineState *prepare(std::string note) {
  unsigned size, count; memcpy(&size, &note[0], 4); memcpy(&count, &note[4], 4);
  std::vector<unsigned> pointers(count); memcpy(pointers.data(), &note[8], count * 4);
  std::vector<unsigned long long> aligned((note.size() - 8 - count * 4 + 7) / 8); char *data = (char *)aligned.data(); memcpy(data, &note[8 + count * 4], note.size() - 8 - count * 4);
  for (unsigned p : pointers) { unsigned long long to; memcpy(&to, data + p, 8); to += (unsigned long long)data; memcpy(data + p, &to, 8); }
  /* the root signature: from its data to an object. The data has its own length at byte 24 */
  void *from; memcpy(&from, data + pointers[0], 8); unsigned length; memcpy(&length, (char *)from + 24, 4);
  ID3D12RootSignature *root = nullptr; ID3D12PipelineState *result = nullptr;
  if (FAILED(create_root_signature(device, 0, from, length, IID_PPV_ARGS(&root)))) return nullptr;
  memcpy(data + pointers[0], &root, 8);
  D3D12_PIPELINE_STATE_STREAM_DESC description = {size, data};
  if (FAILED(create_pipeline(device, &description, IID_PPV_ARGS(&result)))) result = nullptr;
  root->Release();
  return result;
}

static HRESULT our_root_signature(ID3D12Device *self, UINT node, const void *data, SIZE_T size, REFIID type, void **result) {
  HRESULT r = create_root_signature(self, node, data, size, type, result);
  if (SUCCEEDED(r) && result && *result) { std::lock_guard<std::mutex> one_at_a_time(lock); root_signatures[*result].assign((const char *)data, size); }
  return r;
}

static HRESULT our_pipeline(ID3D12Device2 *self, const D3D12_PIPELINE_STATE_STREAM_DESC *description, REFIID type, void **result) {
  std::shared_future<ID3D12PipelineState *> ready; std::string text;
  if (self == device) {
    std::lock_guard<std::mutex> one_at_a_time(lock);
    Note note(*description);
    if (note.complete) { text = note.text(description->SizeInBytes); auto known = pipelines.find(text); if (known != pipelines.end()) ready = known->second; }
  }
  if (ready.valid() && ready.get()) return ready.get()->QueryInterface(type, result);
  HRESULT r = create_pipeline(self, description, type, result); ID3D12PipelineState *made;
  if (SUCCEEDED(r) && !text.empty() && !ready.valid() && SUCCEEDED(((IUnknown *)*result)->QueryInterface(IID_PPV_ARGS(&made)))) {
    std::promise<ID3D12PipelineState *> done; done.set_value(made);
    std::lock_guard<std::mutex> one_at_a_time(lock);
    pipelines[text] = done.get_future().share();
    unsigned size = text.size(); text.insert(0, (const char *)&size, sizeof size);
    fwrite(text.data(), 1, text.size(), file); fflush(file);
  }
  return r;
}

static void use_notes(IUnknown *created) {
  const char *path = getenv("EVO_PIPELINES");
  std::lock_guard<std::mutex> one_at_a_time(lock);
  if (!path || device || !(file = fopen(path, "a+b")) || FAILED(created->QueryInterface(IID_PPV_ARGS(&device)))) return;
  static std::vector<std::packaged_task<ID3D12PipelineState *()>> work; static std::atomic<size_t> next;
  unsigned size; long good = 0; fseek(file, 0, SEEK_END); long end = ftell(file); rewind(file);
  while (fread(&size, sizeof size, 1, file) == 1 && size <= end - ftell(file)) {
    std::string note(size, 0);
    if (fread(&note[0], 1, size, file) != size) break;
    good = ftell(file);
    if (pipelines.count(note)) continue;
    work.emplace_back([note] { return prepare(note); });
    pipelines[note] = work.back().get_future().share();
  }
  if (good != end && ftruncate(fileno(file), good)) perror("pipelines"); /* the last one was cut off */
  fseek(file, 0, SEEK_END); fprintf(stderr, "pipelines: preparing %zu\n", work.size());
  replace(device, DEVICE_CREATE_ROOT_SIGNATURE, our_root_signature, create_root_signature);
  replace(device, DEVICE_CREATE_PIPELINE, our_pipeline, create_pipeline);
  for (unsigned i = 0; i < std::min(8u, std::max(1u, std::thread::hardware_concurrency() / 2)); i++)
    std::thread([] { for (size_t n; (n = next++) < work.size();) work[n](); }).detach();
}

static HRESULT our_device(ID3D12DeviceFactory *self, IUnknown *card, D3D_FEATURE_LEVEL level, REFIID type, void **result) {
  HRESULT r = create_device(self, card, level, type, result);
  if (SUCCEEDED(r) && result && *result) use_notes((IUnknown *)*result);
  return r;
}

/* what Mesa looks for in libd3d12.so */
extern "C" {
HRESULT D3D12GetInterface(REFCLSID what, REFIID type, void **result) {
  HRESULT r = real<HRESULT(REFCLSID, REFIID, void **)>("D3D12GetInterface")(what, type, result);
  if (SUCCEEDED(r) && result && *result && what == DEVICE_FACTORY) replace(*result, FACTORY_CREATE_DEVICE, our_device, create_device);
  return r;
}
HRESULT D3D12CreateDevice(IUnknown *card, D3D_FEATURE_LEVEL level, REFIID type, void **result) {
  HRESULT r = real<HRESULT(IUnknown *, D3D_FEATURE_LEVEL, REFIID, void **)>("D3D12CreateDevice")(card, level, type, result);
  if (SUCCEEDED(r) && result && *result) use_notes((IUnknown *)*result);
  return r;
}
HRESULT D3D12SerializeVersionedRootSignature(const D3D12_VERSIONED_ROOT_SIGNATURE_DESC *d, ID3DBlob **blob, ID3DBlob **error) {
  return real<HRESULT(const D3D12_VERSIONED_ROOT_SIGNATURE_DESC *, ID3DBlob **, ID3DBlob **)>("D3D12SerializeVersionedRootSignature")(d, blob, error); }
HRESULT D3D12GetDebugInterface(REFIID type, void **result) { return real<HRESULT(REFIID, void **)>("D3D12GetDebugInterface")(type, result); }
HRESULT D3D12EnableExperimentalFeatures(UINT n, const IID *features, void *settings, UINT *sizes) {
  return real<HRESULT(UINT, const IID *, void *, UINT *)>("D3D12EnableExperimentalFeatures")(n, features, settings, sizes); }
}
