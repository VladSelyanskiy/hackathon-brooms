from pathlib import Path
import sys
import argparse

def neighbors(a, b):
    return max(abs(a[0]-b[0]), abs(a[1]-b[1])) == 1

def area2(poly):
    return sum(poly[i][0]*poly[(i+1)%len(poly)][1] - poly[(i+1)%len(poly)][0]*poly[i][1]
               for i in range(len(poly)))

def on_segment(p, a, b):
    cross = (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])
    if cross != 0: return False
    return min(a[0],b[0]) <= p[0] <= max(a[0],b[0]) and min(a[1],b[1]) <= p[1] <= max(a[1],b[1])

def orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def segments_intersect(a,b,c,d):
    o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    if o1==0 and on_segment(c,a,b): return True
    if o2==0 and on_segment(d,a,b): return True
    if o3==0 and on_segment(a,c,d): return True
    if o4==0 and on_segment(b,c,d): return True
    return (o1>0) != (o2>0) and (o3>0) != (o4>0)

def has_self_intersection(poly):
    n=len(poly)
    if len(set(poly)) != n: return True
    for i in range(n):
        a,b=poly[i],poly[(i+1)%n]
        for j in range(i+1,n):
            # Adjacent edges share a vertex by definition; ignore these pairs.
            if j==i or j==(i+1)%n or (j+1)%n==i: continue
            c,d=poly[j],poly[(j+1)%n]
            if segments_intersect(a,b,c,d): return True
    return False

def point_location(p, poly):
    # returns 0 outside, 1 boundary, 2 strictly inside
    x,y=p
    inside=False
    n=len(poly)
    for i in range(n):
        a,b=poly[i],poly[(i+1)%n]
        if on_segment(p,a,b): return 1
        if (a[1] > y) != (b[1] > y):
            x_cross = a[0] + (y-a[1])*(b[0]-a[0])/(b[1]-a[1])
            if x_cross > x: inside = not inside
    return 2 if inside else 0

def boundary_inside(poly_a, poly_b):
    # Is any vertex of A strictly inside B, or any segment midpoint strictly inside B?
    for i,a in enumerate(poly_a):
        if point_location(a, poly_b)==2: return True
        b=poly_a[(i+1)%len(poly_a)]
        mid=((a[0]+b[0])/2, (a[1]+b[1])/2)
        if point_location(mid, poly_b)==2: return True
    return False

def same_boundary(a,b):
    if len(a)!=len(b): return False
    n=len(a)
    for start in range(n):
        if b[start]==a[0]:
            if all(a[i]==b[(start+i)%n] for i in range(n)): return True
            if all(a[i]==b[(start-i)%n] for i in range(n)): return True
    return False

def read_boundary(tokens, pos):
    count=int(tokens[pos]); pos+=1
    pts=[]
    for _ in range(count):
        x=int(tokens[pos]); y=int(tokens[pos+1]); pos+=2
        pts.append((x,y))
    return pts,pos

def solve(text):
    tokens=text.split()
    if not tokens: return ''
    pos=0
    N=int(tokens[pos]); pos+=1
    grid=[]
    for _ in range(N+1):
        grid.append(tokens[pos]); pos+=1
    K=int(tokens[pos]); pos+=1
    territories=[]
    for _ in range(K):
        poly,pos=read_boundary(tokens,pos)
        territories.append(poly)
    new_poly,pos=read_boundary(tokens,pos)

    # Validation priority exactly as stated in the task.
    for i in range(len(new_poly)):
        if not neighbors(new_poly[i],new_poly[(i+1)%len(new_poly)]):
            return 'Not neighbors'
    for x,y in new_poly:
        if not (0<=x<=N and 0<=y<=N) or grid[y][x] not in 'RB':
            return 'No point'
    colors={grid[y][x] for x,y in new_poly}
    if len(colors)>1:
        return 'Different colors'
    if has_self_intersection(new_poly):
        return 'Self-intersection'
    if any(same_boundary(new_poly,old) for old in territories):
        return 'Duplicate'
    if any(boundary_inside(new_poly,old) for old in territories):
        return 'Inside'

    enclosed=[]
    for idx,old in enumerate(territories,1):
        # A territory is considered inside when its boundary is strictly inside the new boundary.
        if all(point_location(p,new_poly)!=0 for p in old):
            enclosed.append(idx)
    return 'OK\n' + ' '.join(map(str,enclosed))

def main():
    parser = argparse.ArgumentParser(description='Проверка границы территории (задача из DOCX).')
    parser.add_argument('--input', '-i', default='tests/test01.txt',
                        help='Файл входных данных (по умолчанию tests/test01.txt).')
    parser.add_argument('--answer', '-a', default='tests/answer01.txt',
                        help='Файл с ожидаемым ответом (по умолчанию tests/answer01.txt).')
    parser.add_argument('--output', '-o', help='Сохранить результат в файл.')
    args = parser.parse_args()

    text = Path(args.input).read_text(encoding='utf-8')
    result = solve(text).rstrip()

    if args.output:
        Path(args.output).write_text(result + '\n', encoding='utf-8')

    expected = Path(args.answer).read_text(encoding='utf-8').strip()
    if result.strip() == expected:
        print('Проверка: совпадает с эталоном.')
    else:
        print('Проверка: НЕ совпадает с эталоном.')
        print('Ожидалось:')
        print(expected)
        print('Получено:')
        print(result)

if __name__=='__main__':
    main()
