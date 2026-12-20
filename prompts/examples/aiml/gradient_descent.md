## Intuition
Gradient descent updates parameters opposite to the gradient of the loss surface. The learning rate controls step size. {f1}

## Key Hyperparameters
| Name | Effect | Direction |
|---|---|---|
| Learning rate | Controls step size | Lower if loss oscillates |
| Batch size | Smooths gradient estimate | Raise for stability |

## Overfitting and Underfitting
- High train loss and high val loss signal underfitting. {f2}
- Low train loss and high val loss signal overfitting. {f2}
