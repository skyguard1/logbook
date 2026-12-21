---
title: "TfModelLibProj 设计简介"
date: 2022-04-02 14:33:19
categories:
  - 算法平台
  - 平台工程与评估
---

{% raw %}

<p></p><div>
<div><ul><li>UML类图</li><li>架构</li><li>简单描述<ul><li>配置</li><li>注册模型,模型管理</li><li>使用模型</li></ul></li><li>业务实战<ul></ul></li></ul></div><p>工程地址</p>
<h2>UML类图</h2><p><img alt="图示" loading="lazy" src="/logbook/images/algorithm-platform/a2fb1497c814ec67fb9a.png"/></p>
<h2>架构</h2><p><img alt="图示" loading="lazy" src="/logbook/images/algorithm-platform/1bc28d522288358de0ce.png"/></p>
<h2>简单描述</h2><h4>配置</h4><p>目前配置是本地管理的，用pb定义，格式如下</p>
<pre>//单个模型配置
message Model
{
    optional string model_name          = 1; // 模型名称
    optional string model_file_path     = 2; // 模型文件地址
    optional string model_lib_path      = 3; // 模型lib库地址
    repeated string output_tensor_names = 4; //
    repeated string target_node_names   = 5; //
}

//将指定用户类型添加到活动里
message Confs
{
    repeated Model confs     = 1; // 模型配置列表
}</pre><p>主要管理模型文件地址、lib库地址、模型名称、tensor节点名称等<br/>
一个栗子</p>
<pre>  // esim
  pConf-&gt;set_model_name("esim");
  pConf-&gt;set_model_file_path("/root/trpc-cpp/ft_local/frozen_esim.pb");
  pConf-&gt;set_model_lib_path(
      "/root/trpc-cpp/TfModelLibProj/bazel-bin/src/modellib/alg/esim/"
      "libesim.so");
  pConf-&gt;add_output_tensor_names("classifier/split");
  // pConf-&gt;add_target_node_names("");</pre><h4>注册模型,模型管理</h4><p>这里主要是ModelManager通过读取配置，载入lib库，并统一管理起来。</p>
<pre>bool ModelManager::Register(const PbModelConf::Model &amp;model)
{
    //载入lib库
    auto hMod = ::dlopen(model.model_lib_path().c_str(), RTLD_NOW);
    if (hMod == nullptr)
    {
        SS ss;
        ss &lt;&lt; "can't find dll : " &lt;&lt; model.model_lib_path() &lt;&lt; " | err:" &lt;&lt; dlerror() &lt;&lt; std::endl;
        ManagerErr(EcDlOpenErr, ss.str());
        return false;
    }
    //获取alg实例
    auto fpCreateModel = (FPCreateModel)::dlsym(hMod, CreateFunc.c_str());
    auto fpReleaseModel = (FPReleaseModel)::dlsym(hMod, ReleaseFunc.c_str());
    auto pModel = fpCreateModel();
    if (pModel == nullptr)
    {
        SS ss;
        ss &lt;&lt; "create model : " &lt;&lt; model.model_lib_path() &lt;&lt; " | err : is null" &lt;&lt; std::endl;
        ManagerErr(EcDlOpenErr, ss.str());
        return false;
    }
    //载入模型
    std::vector&lt;std::string&gt; tmpOutputTensorNames;
    for (auto i = 0; i &lt; model.output_tensor_names_size(); ++i)
    {
        tmpOutputTensorNames.emplace_back(model.output_tensor_names(i));
    }
    std::vector&lt;std::string&gt; tmpTargetNodeNames;
    for (auto i = 0; i &lt; model.target_node_names_size(); ++i)
    {
        tmpOutputTensorNames.emplace_back(model.target_node_names(i));
    }

    if (!pModel-&gt;Init(model.model_name(), model.model_file_path(), tmpOutputTensorNames, tmpTargetNodeNames))
    {
        SS ss;
        ss &lt;&lt; " model init : " &lt;&lt; model.model_lib_path() &lt;&lt; " | err : " &lt;&lt; pModel-&gt;ErrMsg() &lt;&lt; std::endl;
        ManagerErr(EcInitParamErr, ss.str());
        return false;
    }
    if (!pModel-&gt;LoadModel())
    {
        SS ss;
        ss &lt;&lt; " model load : " &lt;&lt; model.model_lib_path() &lt;&lt; " | err : " &lt;&lt; pModel-&gt;ErrMsg() &lt;&lt; std::endl;
        ManagerErr(EcLoadModelErr, ss.str());
        return false;
    }
    mModels.insert(std::pair&lt;std::string, ManagerItem&gt;(model.model_name(), ManagerItem(pModel, model, hMod, fpCreateModel, fpReleaseModel)));
    return true;
}</pre><p>TensorFlow模型，是在基类载入的</p>
<pre>//载入模型
// tips : 目前只支持frozen
bool ModelBase::LoadModel() {
  BasePreCheck();

  //导入模型
  // tensorflow::GraphDef graphDef;
  TFCheckStatus(tensorflow::ReadBinaryProto(tensorflow::Env::Default(),
                                            mModelFile, &amp;mGraphDef));

  //将模型设置到创建的Session里
  TFCheckStatus(mSession-&gt;Create(mGraphDef));

  mIsLoad = true;
  return true;
}</pre><h4>使用模型</h4><p>从ModelManager获取模型实例指针，然后调用基类暴露的公共指针</p>
<pre>
    auto pModel = manager.GetModel("esim");
    auto func = ([&amp;]() {
        auto tmpCnt = cnt;
        do
        {
            timeval start;
            gettimeofday(&amp;start, NULL);
            ModelLib::GoDefer([&amp;] {
                std::cout &lt;&lt; "cost : " &lt;&lt; ModelLib::TimeCost(start) &lt;&lt; " ms" &lt;&lt; std::endl;
            });
            models::feature::BaseDocInfo baseDicInfo;
            auto d00 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d00-&gt;mutable_term_info()-&gt;set_word("冰雪奇缘");
            auto d01 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d01-&gt;mutable_term_info()-&gt;set_word("的");
            auto d02 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d02-&gt;mutable_term_info()-&gt;set_word("番外");
            auto d03 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d03-&gt;mutable_term_info()-&gt;set_word("短片");
            auto d04 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d04-&gt;mutable_term_info()-&gt;set_word("原来");
            auto d05 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d05-&gt;mutable_term_info()-&gt;set_word("是");
            auto d06 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d06-&gt;mutable_term_info()-&gt;set_word("这么");
            auto d07 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d07-&gt;mutable_term_info()-&gt;set_word("来");
            auto d08 = baseDicInfo.mutable_tw_title()-&gt;Add();
            d08-&gt;mutable_term_info()-&gt;set_word("的");

            qrw::QRWResult qrwRst;
            auto query0 = qrwRst.mutable_weight_terms()-&gt;Add();
            query0-&gt;mutable_term_info()-&gt;set_word("冰雪奇缘");
            auto t00 = query0-&gt;mutable_basic_terms()-&gt;Add();
            t00-&gt;set_word("冰雪");
            auto t01 = query0-&gt;mutable_basic_terms()-&gt;Add();
            t01-&gt;set_word("奇缘");

            std::vector&lt;ModelLib::PbVoid *&gt; reqParam;
            std::vector&lt;ModelLib::PbVoid *&gt; extParam;
            for (auto i = 0; i &lt; batchSize; ++i)
            {
                reqParam.emplace_back(&amp;baseDicInfo);
                extParam.emplace_back(&amp;qrwRst);
            }
            pModel-&gt;Encode(reqParam, extParam);
            // std::cout &lt;&lt; "encode cost : " &lt;&lt; ModelLib::TimeCost(start) &lt;&lt; " ms" &lt;&lt; std::endl;
            pModel-&gt;Run();
            // std::cout &lt;&lt; "run cost : " &lt;&lt; ModelLib::TimeCost(start) &lt;&lt; " ms" &lt;&lt; std::endl;
            pModel-&gt;Decode();
            // std::cout &lt;&lt; "decode cost : " &lt;&lt; ModelLib::TimeCost(start) &lt;&lt; " ms" &lt;&lt; std::endl;
            // std::cout &lt;&lt; "result : " &lt;&lt; pModel-&gt;Name() &lt;&lt; " | " &lt;&lt; pModel-&gt;ErrCode() &lt;&lt; " | " &lt;&lt; pModel-&gt;ErrMsg() &lt;&lt; std::endl;
        } while (--tmpCnt);
    });</pre><p>esim用到了 Encode 、Run 、Decode这几个接口。</p>
<h2>业务实战</h2><pre>  //预测
  do {
    auto start = std::chrono::system_clock::now();
    ModelLib::GoDefer([&amp;] {
      TRPC_LOG_DEBUG("BatchPredict Total Cost : " &lt;&lt; TimeCost(start) &lt;&lt; " ms");
      TRPC_LOG_DEBUG("BatchPredict Rsp : " &lt;&lt; reply-&gt;DebugString());
    });

    std::vector&lt;ModelLib::PbVoid *&gt; querys;
    std::vector&lt;ModelLib::PbVoid *&gt; docs;
    querys.reserve(vDicInfo.size());
    docs.reserve(vDicInfo.size());

    auto pModel = gManager.GetModel(ESIM_MODEL_NAME);
    if (pModel == nullptr) {
      UpErrMsg(reply, EcGetModelErr, " get esim model err");
      return trpc::Status(EcOk, "");
    }

    for (auto &amp;doc : vDicInfo) {
      querys.emplace_back(&amp;qrwRst);
      docs.emplace_back(&amp;doc);
    }

    // encode
    if (!pModel-&gt;Encode(docs, querys)) {
      UpErrMsg(reply, EcModelEncodeErr, pModel-&gt;ErrMsg());
      return trpc::Status(EcOk, "");
    }
    TRPC_LOG_DEBUG("BatchPredict Encode Cost : " &lt;&lt; TimeCost(start) &lt;&lt; " ms");
    // run
    if (!pModel-&gt;Run()) {
      UpErrMsg(reply, EcModelRunErr, pModel-&gt;ErrMsg());
      return trpc::Status(EcOk, "");
    }
    TRPC_LOG_DEBUG("Run Cost : " &lt;&lt; TimeCost(start) &lt;&lt; " ms");
    // decode
    pModel-&gt;Decode();
    // rst
    auto vPredict = pModel-&gt;Output();
    if (vPredict.size() == 0) {
      UpErrMsg(reply, EcModelResultErr,
               "model result err : " + pModel-&gt;ErrMsg());
      return trpc::Status(EcOk, "");
    }
    auto datas = reply-&gt;mutable_datas();
    TRPC_LOG_DEBUG("Tensor Out : " &lt;&lt; vPredict[0].DebugString());
    // need index so not for(const auto &amp;prdict : vPredict)
    for (auto i = 0; i &lt; request-&gt;data().docs_size(); ++i) {
      auto data = datas-&gt;Add();
      data-&gt;set_doc_id(request-&gt;data().docs(i).doc_id());
      data-&gt;set_score(vPredict[0].matrix&lt;float&gt;()(i, 0));
    }
  } while (0);</pre></div>
<p><br/></p><p><br/></p>

{% endraw %}
