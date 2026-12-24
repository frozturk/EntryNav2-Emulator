"""shader-info.py SHADER...: what is in a car shader and how make-shaders.py translates each instruction (as root in WSL).
SHADER is the path below /home/cpbuild/evo-root/opt/hmi/data/ro, as run.sh prints it"""
import importlib.util
import pathlib
import sys

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('shaders', pathlib.Path(__file__).resolve().parent.parent / 'standins/make-shaders.py')
shaders = importlib.util.module_from_spec(spec); spec.loader.exec_module(shaders)
for name in sys.argv[1:]:
    data = (pathlib.Path('/home/cpbuild/evo-root/opt/hmi/data/ro') / name).read_bytes()
    symbols, program = shaders.read_symbols(data), shaders.read_program(data)
    print('==', name)
    for symbol, v in symbols.items():
        print('  ', symbol, v['type'], 'kind', v['kind'], 'at', v['offset'], 'count', v['count'])
    print('   numbers', {i: round(x, 4) for i, x in enumerate(program['numbers']) if x}, 'inputs', program['inputs'])
    translator = shaders.Translator(program, symbols); run = translator.run

    def show(word):
        n = len(translator.lines); kind = next((k for k, (care, want, _) in shaders.FIELDS.items() if word & care == want), '?')
        try:
            run(word)
        finally:
            print('%016x %-8s' % (word, kind), ' ; '.join(translator.lines[n:]))
    translator.run = show
    try:
        translator.body()
    except shaders.Unknown as e:
        print('NOT TRANSLATED:', e)
