## Intuition
Logistic regression passes a weighted linear sum through a sigmoid curve to output a probability between 0 and 1. {f1}

## Math
$$p(y=1 \mid x) = \frac{1}{1 + e^{-(w^T x + b)}}$$

- $x$: input feature vector {f2}
- $w$: learned weight vector {f2}
- $b$: bias scalar {f2}
- $y$: binary class label {f2}

## Loss and Optimization
Minimize binary cross-entropy loss with gradient descent updates on $w$ and $b$. {f3}

::: warning
Unscaled features slow gradient descent convergence and distort L2 regularization. {f4}
:::
