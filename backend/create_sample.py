import pandas as pd
import numpy as np

np.random.seed(42)

data = {
    'date': pd.date_range('2024-01-01', periods=100),
    'region': np.random.choice(['North', 'South', 'East', 'West'], 100),
    'product': np.random.choice(['Product A', 'Product B', 'Product C'], 100),
    'sales': np.random.randint(100, 1000, 100),
    'units': np.random.randint(1, 50, 100),
}

df = pd.DataFrame(data)
df.to_csv('sample_sales.csv', index=False)
print("Created sample_sales.csv")