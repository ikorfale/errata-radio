import sys,time,os; sys.path.insert(0,'tv2'); import scene2 as s
class N: notes=[]; now={"daypart":"deep-night","bpm":50,"brightness":.2,"movement":"x","key":"y"}
sc=s.Scene(N()); t0=1798309200; sc.render(t0); a=time.time()
for n in range(1,45): sc.render(t0+n/15)
print(sys.argv, os.environ.get('OMP_NUM_THREADS'), 44/(time.time()-a),'fps')
