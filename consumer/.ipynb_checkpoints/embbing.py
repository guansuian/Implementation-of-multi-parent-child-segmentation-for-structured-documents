from zai import ZhipuAiClient

client = ZhipuAiClient(api_key="37fc2c181cec4931aec260d3f68a3506.Cwk7Bv3T3qCmraqI")
response = client.embeddings.create(
    model="embedding-3", #填写需要调用的模型编码
    input=[
        "美食非常美味，服务员也很友好。",
        "这部电影既刺激又令人兴奋。",
        "阅读书籍是扩展知识的好方法。"
    ],
)
print(response)