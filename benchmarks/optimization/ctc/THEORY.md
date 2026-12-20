# A bounded CTC word event

A reader may emit extra text from a neighboring field. Test whether every unwanted **emission** can be put on the outside, given two fixed output-frame cuts. This appendix derives the event mass, gives matching order bounds on the number of forward states, and supplies a second transition algorithm. All claims are specific to the model below. The frame of an emission does not determine which source pixels caused it.

## The event

Let a length-$T$ raw path use $C$ classes including blank. A nonblank class emits when it differs from its immediate predecessor. Treat the frame before frame zero as blank. Keep the emission times $t_0<\dots<t_{n-1}$ and emitted class sequence $s$ as well as the collapsed text. The requested sequence $y$ contains $m$ nonblank classes. Two class IDs with the same displayed glyph still differ as symbols.

Write $N(u)$ for the count of emission starts strictly before frame $u$. For $0\le L,R\le T$, accept exactly when some integer $i$ satisfies

$$
0\le i,\quad i+m\le n,\quad s[i:i+m]=y,\quad i\le N(L),\quad i+m\ge N(R).
$$

The last two inequalities require every discarded prefix emission to start before $L$ and every discarded suffix emission to start at or after $R$. A plateau starting outside and continuing inside counts once at its start. A match may extend beyond the designated middle. For instance when $L<R$, all emission starts in the half-open interval $[L,R)$ must be part of the literal, and there can also be matching emissions before or after it. Even an empty middle can be compatible. This is a permissive test of alignment timing.

With $(0,T)$ only the full word is possible. With $(T,0)$ any substring is eligible. These two events bound every intermediate result, including when $R<L$. For a raw path $a,\mathrm{blank},a,\mathrm{blank},a$ and word $aa$, both occurrences qualify under $(2,4)$. Accept that path once. A sum over matching cuts would assign double its mass.

Normalize each validated frame of class scores separately. The requested quantity is the sum, over accepted raw paths, of the products of those normalized frame probabilities. The product is a CTC model assumption. Treat it as model evidence. Calibration and verification of the underlying source require separate tests.

## A deterministic forward calculation

After any processed raw prefix, consider its emitted list $s$ and the number $q$ of its emissions starting at or after $L$. Before accepting a path permanently, keep the set

$$
D=\{p: 0\le p\le m,\ p\ge q,\ y[0:p] \text{ is a suffix of } s\}.
$$

The discarded prefix then consists only of emissions before $L$. The initial set is $\{0\}$. On blank or an immediate repeat keep $D$ unchanged. On a new emission $c$ at time $t$, replace it with

$$
\{p+1: p\in D,\ p<m,\ y[p]=c\}
\;\cup\;
\{0: t<L\}.
$$

A positive partial match must extend a previous suffix. An empty match survives only if the just emitted symbol is discardable on the left. The **set** can first become empty only on an emission at or after $L$, when restarting is permanently unavailable. It then stays empty. The empty set and the viable set $\{0\}$ are different.

At the start of any frame $t\ge R$, if $m\in D$, accept irrevocably. Every later emission may be assigned to the right. Also accept if $m\in D$ at the end. To see completeness, consider any qualifying occurrence. After its last emission, the set contains $m$. Further emissions may only begin at or beyond $R$, so absorption occurs before the first such emission or at end of input. For an empty target the same argument uses the split after the discarded prefix. Conversely an accepting transition witnesses a qualifying split. The state is deterministic given the raw prefix and previous raw class. Summing the masses of transitions into the same state therefore counts each path exactly once. Upon absorption the mass of all possible continuations sums to one.

[The integer oracle](exact.py) retains a literal longest matching suffix and $q$. The next longest suffix can be obtained by appending the new emission and discarding initial letters until a target prefix remains. Any longer match would have had a longer predecessor. If its length falls below $q$, no viable suffix remains. This implementation uses Python integer weights for complete raw classes and an exact rational denominator. [The sparse recurrence](sparse.py) instead uses sets packed into integers.

## Why a subset explosion is avoidable

Suppose $D$ is nonempty and $j=\max D$. All shorter viable matches are exactly the lengths $p\ge q$ for which $y[0:p]$ is a suffix of $y[0:j]$. Call the full list of these border lengths, before testing $q$, $B_j$, including $0$ and $j$. For a given $j$ there are at most $j+1$ possible nonempty terminal segments of $B_j$. There are at most

$$
N=\frac{(m+1)(m+2)}{2}
$$

nonempty sets across all $j$.

When $j>0$, the previous raw class is either blank or $y[j-1]$. Any unbroken nonblank run is the last emission, which fixes its identity. When $D=\{0\}$, retain each previous class except $y[0]$ for nonempty $y$. The first target class could not have appeared last without leaving a length-one match. In particular, two unrelated classes cannot be treated as one before the left cut. A continued run of the same exterior class causes no emission across $L$. Switching to a different exterior class at $L$ produces an interior mismatch.

For $m\ge1$, before the right cut there are at most $2(N-1)+(C-1)+1=2N+C-2$ deterministic states, including rejection. At or after the right cut all sets containing $m$ can be merged with acceptance. This can only reduce the bound. This is a width bound at a fixed frame for a known target, horizon and cuts. An autonomous machine with its own time counter would need to represent time as well.

## A sparse implementation

The alternative kernel uses two masses per mask with positive maximum $j$, one for blank and one for the last emission. For $\{0\}$ it tracks the total and one vector for the previous nonblank class. Any emission of the first target class from this state is new.

While $t<L$, there are at most $m+1$ masks. Each is a full border set. Every nonblank class absent from $y$ leaves exactly $\{0\}$ among paths still active after the emission, including when that symbol repeats. Multiply its probability by the sum of all remaining masses once. For each symbol present in $y$, separately accumulate repeat, advance and restart contributions. For example, if the current candidate symbol is the last emitted class, only blank mass can advance. The already nonblank mass repeats. This avoids subtracting nearly equal floating-point numbers.

At $t\ge L$, reaching $\{0\}$ requires a blank or a continued exterior run starting earlier. The vector of nonblank previous-class masses therefore needs only elementwise multiplication by the next frame. For all other masks, blank and repeat transitions are immediate. To emit a new symbol, iterate only over distinct classes that extend some live length. One bit operation removes all lengths extending with that same class.

### Work bound

Assume a packed mask fits one machine word and count a class probability and an arithmetic or mask operation as constant cost. The implementation supports $m\le32$. The prefix phase costs $O(C+m^2)$ per frame by direct enumeration. After $L$, the number of masks alone gives no bound on the number of distinct outgoing labels per mask. The following argument bounds their total.

Fix $j>0$. All proper borders $u$ of $y[0:j]$ with $2u>j$ have the **same extension symbol** $y[u]$. Indeed, take two of them $u,v$. Since the length-$v$ suffix equals the length-$v$ prefix, shifting index $u$ back by $j-v$ gives $y[u]=y[u+v-j]$. Using the length-$u$ border gives $y[v]=y[u+v-j]$.

Let $b$ be the greatest border no larger than $j/2$, possibly zero. All borders up to $b$ form $B_b$. Let $E(j)$ count distinct extending symbols summed over all terminal segments of $B_j$. The longest length $j$ contributes at most $j+1$ times. The group of long proper borders contributes at most $j$ times. The remaining contributions are bounded by $E(b)$. Thus

$$
E(j)\le 2j+1+E(b),\quad b\le j/2,\quad E(0)\le1.
$$

In particular $E(j)\le5j+1$ by induction, checking $j=1$ directly. Summing over $j$ gives $O(m^2)$ extensions per frame. With the separate vector this gives $O(T(C+m^2))$ arithmetic work and $O(C+m^2)$ live state. The Python adapter also stores the input, normalized target columns and frame totals. The bound on live state excludes these fixed observations.

The state bound applies to both recurrences. The operation count here is for the sparse kernel. For comparison, the reviewed SDK code stores $k+1$ entries per mask for $k$ distinct target classes and blank. It loops over all $k$ symbols for each mask. Before the left cut it also sums across classes for each transition, which costs $O((m+1)(k+1)^2)$ per frame. After the cut the same summation occurs only on the $O(m^2)$ successful extension edges counted above. Including the separate vector, a sufficient time bound for that implementation is $O(T(C+(m+1)^2(k+1)))$.

## A tight deterministic width

For $m\ge1$ take $y=a^m$ and choose $L\le n<R$ with a cut between processed and future raw frames at $n$. Allow at least $2m+2$ frames in each of the four segments before $L$, between $L$ and $n$, between $n$ and $R$, and after $R$. Times exactly equal to a cut start the next segment. Blank padding permits any shorter construction.

For every $0\le q\le u\le m$, emit $u-q$ copies of $a$ before $L$, then $q$ copies before $n$. Separate copies by blanks. This gives $D=[q,u]$ in integer lengths. End on blank, or if $u>0$, on the last raw $a$. For the nonblank ending with $q=0$ extend the last early run continuously through $n-1$. The state $\{0\}$ can also end on any constant foreign nonblank class carried across $L$. More than $m$ mandatory emissions give a rejecting prefix.

Every listed state can be distinguished by a future raw sequence.

1. Begin with a blank to synchronize previous classes. Appending only $m-j$ suffix emissions after $R$ tests $u\ge j$. Appending $m-j$ interior emissions and then $m$ suffix emissions tests $q\le j$.
2. For two versions of the same interval with distinct last classes blank and $a$, append $m-q+1$ interior runs of $a$, starting immediately at $n$. The first counts as a repeat only after $a$. Exactly this version stays within the mandatory length.
3. To test a foreign class $f$ at $\{0\}$, start immediately with $f$, then a blank and $m$ interior copies of $a$. Only a repeat of $f$ can avoid an interior foreign emission.

Every viable state has some accepting continuation. Rejection has none. These $2N+C-2$ different continuation behaviors meet the upper bound.

The deterministic count alone does not give the same lower bound for a linear weighted recurrence. For $L\le R$ with only blank and $a$ and a unary target, it suffices to have at least $m$ emissions overall and at most $m$ inside $[L,R)$. The two failure events are disjoint. Two ordinary emission counters capped at $m+1$ can therefore score this example in linear state.

## A lower bound for weighted forward state

Consider a one-pass algorithm whose forward row vector is multiplied at each frame by a matrix determined by that frame and the fixed problem, with a linear scalar readout. Matrices may depend on time. Entries may be signed. For $C\ge3$ and $m\ge3$, in the worst case any such exact algorithm needs at least

$$
k(k+1)+C-3,\qquad k=\lfloor(m-1)/2\rfloor
$$

coordinates at a cut. The linear state width is thus $\Theta(C+m^2)$ in this model. This result does not bound arbitrary nonlinear algorithms, the number of bits of precision or the time for a particular input.

### Proof by a matrix of continuations

Choose $y=a^k b^{m-2k} a^k$ with distinct $a,b$ and use the same four long segments as above. At cut $n$, form an acceptance matrix with processed raw prefixes as rows and future raw suffixes as columns. Its entries are zero or one. These raw sequences are obtained by supplying one-hot frame distributions. A width-$d$ linear forward calculation factors this matrix through $d$ coordinates. Its rank is at most $d$.

Use ordered pairs $(i,x)$ with $0\le i<x\le k$, sorted lexicographically. There are $s=k(k+1)/2$ of them. For each $x$ form prefixes $P_{i,x}$ for $0\le i\le x$. Emit $a^k b^{m-2k}a^{x-i}$ before $L$ and $a^i$ in $[L,n)$. There are two versions, ending on blank or on $a$. When $i=0$, the latter continues an early $a$ through the cut. The possible matched lengths are precisely

$$
\{i,i+1,\ldots,x\}\cup\{m-k+x\}.
$$

A suffix consisting only of $a$ contributes a length in the interval. A suffix containing $b$ must include all $k$ initial occurrences of $a$ to match a prefix of $y$.

For each column $(p,z)$ with $0\le p<z\le k$, request future emissions

$$
a^{k-p} b^{m-2k} a^k.
$$

Put its first $k+1-z$ emissions before $R$, and the rest at or after $R$. These first emissions are all $a$ since $p<z$. Use either a synchronizing blank at $n$ or an immediate first $a$. Let $\delta=1$ exactly when both the prefix ends in $a$ and the continuation begins immediately in $a$, and zero otherwise. The effective future text loses $\delta$ initial occurrences of $a$ by repetition, leaving $k+1-z-\delta$ mandatory future emissions.

A short candidate length from the interval completes precisely when it equals $p+\delta$ and lies between $i$ and $x$. All its remaining symbols are then supplied. The long candidate requires $k-x$ more occurrences of $a$, so it works when $p+\delta\le x$ and $k+1-z-\delta\le k-x$. Thus the entry is

$$
[p+\delta\le x]\, [\,x<z+\delta\ \text{or}\ i\le p+\delta\,].
$$

Subtract the row for $P_{i+1,x}$ from the row for $P_{i,x}$ within each version, taking the differences simultaneously. The result is

$$
[p+\delta=i]\,[z+\delta\le x].
$$

Write $H$ for the block with $\delta=0$. It is unit lower triangular in the pair order. The block $J$ for $\delta=1$ is strictly lower triangular since every nonzero column has $p=i-1$. With the two prefix endings crossed against the two continuation beginnings the transformed block is

$$
\begin{pmatrix}H&H\\H&J\end{pmatrix}.
$$

Subtract the first row block from the second. The diagonal blocks become $H$ and $J-H$, both invertible, giving rank $2s$. Taking row combinations cannot increase the original rank.

For each additional nonblank class $f$ distinct from $a,b$, add a row carrying $f$ continuously from frame zero through $n-1$. Add a column beginning immediately with $f$, then blank and the entire target before $R$. All earlier rows reject this continuation because they emit a foreign class in the middle. The new rows and columns form an identity block since only the matching $f$ repeats across the cut. This adds $C-3$ to the rank, as claimed.

The [construction checks](bounds.py) verify these block entries with integer comparisons for short targets and examples up through 32 symbols. The proof is a direct factorization argument. The deterministic width and the linear rank describe different models. Neither result implies that a model has recognized a glyph correctly.
