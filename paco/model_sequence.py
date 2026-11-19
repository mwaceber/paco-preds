"""A small, trainable football-form Transformer encoder in NumPy (CPU only)."""
import numpy as np


def layer_norm(values):
    centered=values-values.mean(axis=-1,keepdims=True)
    inv=1/np.sqrt(np.mean(centered**2,axis=-1,keepdims=True)+1e-5)
    return centered*inv,inv


def norm_gradient(gradient,normalized,inv):
    return inv*(gradient-gradient.mean(axis=-1,keepdims=True)
                -normalized*(gradient*normalized).mean(axis=-1,keepdims=True))


def sum_outer(a,b):
    return a.reshape(-1,a.shape[-1]).T@b.reshape(-1,b.shape[-1])


class FormTransformer:
    """One attention head, position encoding, two residuals, layer norms and FFN."""
    def __init__(self,classes,seed=1904,width=8):
        self.width,self.classes,self.seed=width,classes,seed
        rng=np.random.default_rng(seed)
        self.w={}
        for name,shape in {'input':(6,width),'q':(width,width),'k':(width,width),
                            'v':(width,width),'o':(width,width),'ff1':(width,width*2),
                            'ff2':(width*2,width),'out':(width+2,classes)}.items():
            self.w[name]=rng.normal(0, .55/np.sqrt(shape[0]), size=shape)
        self.w['bias']=np.zeros(classes)
        self.w['cls']=rng.normal(0,.1,width)
        j=np.arange(width)
        angles=np.arange(7)[:,None] * 10000**(-2*(j//2)/width)
        self.pos=.15*np.where(j%2,np.cos(angles),np.sin(angles))

    def forward(self,x):
        seq=x[:,-36:].reshape(-1,6,6)
        static=x[:,[0,1]]
        w=self.w
        e=np.concatenate((np.broadcast_to(w['cls'],(len(x),1,self.width)),seq@w['input']),axis=1)+self.pos
        q,k,v=(e@w[n] for n in ('q','k','v'))
        logits=q@k.swapaxes(1,2)/np.sqrt(self.width)
        exp=np.exp(logits-logits.max(axis=2,keepdims=True))
        att=exp/exp.sum(axis=2,keepdims=True)
        context=att@v
        n1,inv1=layer_norm(context@w['o']+e)
        ff=np.tanh(n1@w['ff1'])
        n2,inv2=layer_norm(ff@w['ff2']+n1)
        head=np.column_stack((n2[:,0,:],static))
        logits=head@w['out']+w['bias']
        probs=np.exp(logits-logits.max(axis=1,keepdims=True))
        probs/=probs.sum(axis=1,keepdims=True)
        return probs,(seq,e,q,k,v,att,context,n1,inv1,ff,n2,inv2,head)

    def gradients(self,x,y):
        p,cache=self.forward(x)
        seq,e,q,k,v,att,context,n1,inv1,ff,n2,inv2,head=cache
        grad=p.copy()
        grad[np.arange(len(x)),y]-=1
        grad/=len(x)
        w=self.w
        dw={'out':head.T@grad,'bias':grad.sum(axis=0)}
        g2=np.zeros_like(n2)
        g2[:,0,:]=(grad@w['out'].T)[:,:self.width]
        residual=norm_gradient(g2,n2,inv2)
        dw['ff2']=sum_outer(ff,residual)
        gf=(residual@w['ff2'].T)*(1-ff**2)
        dw['ff1']=sum_outer(n1,gf)
        g1=norm_gradient(residual+gf@w['ff1'].T,n1,inv1)
        dw['o']=sum_outer(context,g1)
        gc=g1@w['o'].T
        ga=gc@v.swapaxes(1,2)
        gs=att*(ga-(att*ga).sum(axis=2,keepdims=True))/np.sqrt(self.width)
        gq,gk,gv=gs@k,gs.swapaxes(1,2)@q,att.swapaxes(1,2)@gc
        for key,upstream in [('q',gq),('k',gk),('v',gv)]:
            dw[key]=sum_outer(e,upstream)
        ge=g1+gq@w['q'].T+gk@w['k'].T+gv@w['v'].T
        dw['input']=sum_outer(seq,ge[:,1:,:])
        dw['cls']=ge[:,0,:].sum(axis=0)
        return dw

    def fit(self,x,y):
        y=np.asarray(y,dtype=int)
        rng=np.random.default_rng(self.seed)
        m={n:np.zeros_like(w) for n,w in self.w.items()}
        v={n:np.zeros_like(w) for n,w in self.w.items()}
        step=0
        for epoch in range(8):
            order=rng.permutation(len(x))
            for start in range(0,len(x),256):
                idx=order[start:start+256]
                dw=self.gradients(x[idx],y[idx])
                step+=1
                for n,g in dw.items():
                    g=np.clip(g,-1.,1.)
                    m[n]=.9*m[n]+.1*g
                    v[n]=.999*v[n]+.001*g*g
                    self.w[n]-=.0017*(m[n]/(1-.9**step))/(np.sqrt(v[n]/(1-.999**step))+1e-8)
        return self

    def predict_proba(self,x):
        return np.concatenate([self.forward(x[i:i+512])[0] for i in range(0,len(x),512)])
