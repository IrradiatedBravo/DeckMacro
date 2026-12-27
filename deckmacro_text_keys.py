"""US/UK QWERTY keyboard-code mapping for ordinary text, not clipboard emulation."""
from deckmacro_core import parse_keys

BASE = {
    ' ':'SPACE','\n':'ENTER','\t':'TAB','-':'MINUS','=':'EQUAL','[':'LEFTBRACE',']':'RIGHTBRACE',
    ';':'SEMICOLON',"'":'APOSTROPHE',',':'COMMA','.':'DOT','/':'SLASH','`':'GRAVE',
    '_':'SHIFT+MINUS','+':'SHIFT+EQUAL','{':'SHIFT+LEFTBRACE','}':'SHIFT+RIGHTBRACE',
    ':':'SHIFT+SEMICOLON','<':'SHIFT+COMMA','>':'SHIFT+DOT','?':'SHIFT+SLASH',
    '!':'SHIFT+1','$':'SHIFT+4','%':'SHIFT+5','^':'SHIFT+6','&':'SHIFT+7','*':'SHIFT+8',
    '(':'SHIFT+9',')':'SHIFT+0',
}
US={'@':'SHIFT+2','"':'SHIFT+APOSTROPHE','#':'SHIFT+3','~':'SHIFT+GRAVE','\\':'BACKSLASH','|':'SHIFT+BACKSLASH'}
UK={'@':'SHIFT+APOSTROPHE','"':'SHIFT+2','#':'BACKSLASH','~':'SHIFT+BACKSLASH','\\':'102ND','|':'SHIFT+102ND','£':'SHIFT+3'}

def text_codes(text,layout='uk'):
    if not isinstance(text,str) or len(text)>10000:raise ValueError('Text must be a string of at most 10,000 characters.')
    if layout not in ('uk','us'):raise ValueError('Keyboard layout must be uk or us.')
    symbols={**BASE,**(UK if layout=='uk' else US)}
    result=[]
    for char in text:
        if 'a'<=char<='z':key=char.upper()
        elif 'A'<=char<='Z':key='SHIFT+'+char
        elif '0'<=char<='9':key=char
        elif char in symbols:key=symbols[char]
        else:raise ValueError(f'Unsupported character {char!r} for {layout.upper()} keyboard mapping.')
        result.append(parse_keys(key))
    return result
