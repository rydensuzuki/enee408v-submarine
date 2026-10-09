"""The Submarine Shuffle: finite, selectable bench choreography."""
MOTORS=('HL','HR','VL','VR','LAT')


def build_show(selected, effort):
    if not isinstance(selected,list) or not selected or len(set(selected))!=len(selected) or any(m not in MOTORS for m in selected):
        raise ValueError('Select at least one connected motor, without duplicates.')
    steps=[]
    def add(name,pattern,ms=2000):
        values=[round(pattern.get(m,0)*effort,2) if m in selected else 0 for m in MOTORS]
        if any(values):
            steps.append(dict(name=name,values=values,hold_ms=ms,pause_ms=800))
    for m in MOTORS:
        if m in selected:
            add('Roll call · '+m,{m:1})
    for m in reversed(MOTORS):
        if m in selected:
            add('Moonwalk · '+m,{m:-1})
    for name,pattern in [
        ('Horizontal duet',{'HL':1,'HR':1}),
        ('Vertical duet',{'VL':1,'VR':1}),
        ('Yaw twist',{'HL':-1,'HR':1}),
        ('Roll seesaw',{'VL':1,'VR':-1}),
        ('Diagonal wave A',{'HL':1,'VL':1}),
        ('Diagonal wave B',{'HR':1,'VR':1}),
    ]:
        if all(m in selected for m in pattern):
            add(name,pattern)
    add('Curtain call · together',{m:1 for m in selected})
    add('Final bow · reverse',{m:-1 for m in selected})
    return steps


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Preview The Submarine Shuffle. Does not connect to hardware.')
    parser.add_argument('--motors',nargs='+',choices=MOTORS,default=list(MOTORS))
    parser.add_argument('--effort',type=float,default=.40)
    args=parser.parse_args()
    if not 0<args.effort<=.50:
        parser.error('Use effort above zero and at most 0.50.')
    steps=build_show(args.motors,args.effort)
    print('THE SUBMARINE SHUFFLE — preview only\nOrder: HL HR VL VR LAT')
    for i,s in enumerate(steps,1):
        print(f"{i:2}. {s['name']}: {s['values']} · {s['hold_ms']} ms, then STOP and {s['pause_ms']} ms pause")
    print('Finish stopped/disarmed. Start the real show from the GUI after checking the setup.')
